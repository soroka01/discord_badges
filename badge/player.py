"""The queue of games. One game at a time, because Discord registers only one running game."""
from __future__ import annotations

import logging
import math
import random
import time
from pathlib import Path

from .catalog import Catalog, Game
from .console import Console
from .discord import find_discord_log
from .files import PLAY_DIR, STUB_PATH
from .journal import History, Journal
from .session import POLL, Result, Session
from .settings import Settings
from .standin import build_stub
from .text import games_text, long_clock

log = logging.getLogger(__name__)

MAX_FAILURES = 5


class Player:
    def __init__(self, ui: Console, catalog: Catalog, journal: Journal, history: History) -> None:
        self.ui = ui
        self.catalog = catalog
        self.journal = journal
        self.history = history

    def play_new(self, settings: Settings, limit: int = 0) -> None:
        """New games one after another until the goal from the settings, or `limit` of them."""
        if not self.ready():
            return
        queue = self.catalog.untried(self.journal, settings.only_games)
        if not queue:
            self.ui.line('Новых игр в списке не осталось: все уже в журнале.', 'ok')
            return
        played = len(self.journal.played)
        # goal 0 means every game in the list
        todo = limit or (settings.games_to_play - played if settings.games_to_play else len(queue))
        if todo <= 0:
            self.ui.line(f'Цель уже достигнута: сыграно {played}. Увеличьте «Игр всего» в настройках.', 'ok')
            return
        todo = min(todo, len(queue))
        random.shuffle(queue)
        log.info('Игр к запуску: %d, примерно %s. Q — остановить после партии, Ctrl+C — сразу.', todo,
                 long_clock(todo * settings.seconds_per_game + (todo - 1) * settings.pause_seconds))
        if self._play_queue(queue, played + todo, settings):
            self.ui.line(f'Готово: в журнале {games_text(len(self.journal.played))}.', 'ok')
        else:
            self.ui.line(f'Остановлено: в журнале {games_text(len(self.journal.played))}.', 'warn')

    def play_one(self, game: Game, seconds: int, hidden: bool) -> None:
        log_path = find_discord_log()
        if log_path is None:
            self._report_no_discord()
            return
        log.info('Q — остановить после партии, Ctrl+C — сразу (время тогда не засчитывается в журнал).')
        self._session(log_path, game, seconds, hidden).run(f'в журнале {len(self.journal.played)}')

    def ready(self) -> bool:
        """Discord is running and the stand-in program is built."""
        if find_discord_log() is None:
            self._report_no_discord()
            return False
        if not STUB_PATH.exists():
            with self.ui.task('Собираю заглушку игры (один раз)…'):
                build_stub()
        return True

    def _play_queue(self, queue: list[Game], goal: int, settings: Settings) -> bool:
        """Play until the journal has `goal` games or the queue ends; returns False if stopped earlier."""
        failures = 0
        while True:
            log_path = find_discord_log()
            if log_path is None:
                log.warning('Discord закрыт. Журнал сохранён.')
                return False
            session = self._session(log_path, queue.pop(), settings.seconds_per_game, settings.hidden_window)
            result = session.run(f'сыграно {len(self.journal.played)} из {goal}')
            failures = failures + 1 if result is Result.FAILED else 0
            if failures >= MAX_FAILURES:
                log.error('%d партий подряд не засчитаны. Проверьте Discord (показ игры включён?), '
                          'антивирус и права на папку %s.', failures, PLAY_DIR)
                return False
            if len(self.journal.played) >= goal or not queue:
                return True
            if session.stop_requested or self._pause(settings.pause_seconds):
                return False

    def _session(self, log_path: Path, game: Game, seconds: int, hidden: bool) -> Session:
        return Session(self.ui, self.journal, self.history, log_path, game, seconds, hidden)

    def _pause(self, seconds: int) -> bool:
        """Countdown between games; returns True if Q was pressed."""
        end = time.monotonic() + seconds
        try:
            while (left := end - time.monotonic()) > 0:
                if self.ui.stop_pressed():
                    return True
                self.ui.status(f'Следующая партия через {math.ceil(left)} с   Q — стоп')
                time.sleep(POLL)
        finally:
            self.ui.idle()
        return False

    def _report_no_discord(self) -> None:
        self.ui.line('Discord не запущен, игры не засчитаются. Запустите приложение и повторите.', 'warn')
