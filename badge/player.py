"""Playing: one game at a time, because Discord registers only one running game."""
from __future__ import annotations

import logging
import math
import random
import time
from dataclasses import dataclass

from .catalog import Catalog, Game
from .console import Console, clock, games_text, long_clock, shorten
from .discord import DiscordLog, discord_running
from .standin import PLAY_DIR, STUB_PATH, StandIn, build_stub
from .storage import Journal, append_history

log = logging.getLogger(__name__)

MAX_FAILURES = 5
LOG_DELAY = 2  # Discord writes the end-of-game record right after the process exits


@dataclass
class Session:
    counted: bool = False
    mistaken: bool = False
    stop: bool = False


class Player:
    def __init__(self, ui: Console, catalog: Catalog) -> None:
        self.ui = ui
        self.catalog = catalog

    def play_new(self, config: dict, limit: int = 0) -> None:
        """New games one after another until the goal from the settings, or `limit` of them."""
        if not self._ready():
            return
        journal = Journal()
        pool = self.catalog.untried(journal, config['only_games'])
        if not pool:
            self.ui.line('Новых игр в списке не осталось: все уже в журнале.', 'ok')
            return
        goal = config['games_to_play']  # 0 means every game in the list
        todo = limit or (goal - len(journal.played) if goal else len(pool))
        if todo <= 0:
            self.ui.line(f'Цель уже достигнута: сыграно {len(journal.played)}. '
                         'Увеличьте «Игр всего» в настройках.', 'ok')
            return
        todo = min(todo, len(pool))
        random.shuffle(pool)
        seconds, pause = config['seconds_per_game'], config['pause_seconds']
        total = len(journal.played) + todo
        log.info('Игр к запуску: %d, примерно %s. Q — остановить после партии, Ctrl+C — сразу.',
                 todo, long_clock(todo * seconds + (todo - 1) * pause))

        failures = 0
        while len(journal.played) < total and pool:
            if discord_running() is False:
                log.warning('Discord закрыт, остановка. Журнал сохранён.')
                return
            session = self._run(pool.pop(), seconds, config['hidden_window'], journal,
                                f'сыграно {len(journal.played)} из {total}')
            failures = 0 if session.counted or session.mistaken else failures + 1
            if failures >= MAX_FAILURES:
                log.error('%d партий подряд не засчитаны. Проверьте Discord (показ игры включён?), '
                          'антивирус и права на папку %s.', failures, PLAY_DIR)
                return
            more = len(journal.played) < total and pool
            if session.stop or (more and self._pause(pause)):
                self.ui.line(f'Остановлено: в журнале {games_text(len(journal.played))}.', 'warn')
                return
        self.ui.line(f'Готово: в журнале {games_text(len(journal.played))}.', 'ok')

    def play_chosen(self, config: dict) -> None:
        """One chosen game for a chosen time: for Quests that ask to play a game and for Game Time."""
        if not self._ready():
            return
        journal = Journal()
        game = self._choose(journal, config['only_games'])
        if game is None:
            return
        minutes = self.ui.ask_int('Сколько минут играть', 15)
        if not minutes:
            return
        log.info('Q — остановить после партии, Ctrl+C — сразу (время тогда не засчитывается в журнал).')
        self._run(game, minutes * 60, config['hidden_window'], journal, f'в журнале {len(journal.played)}')

    def _ready(self) -> bool:
        if discord_running() is False:
            self.ui.line('Discord не запущен, игры не засчитаются. Запустите приложение и повторите.', 'warn')
            return False
        if not STUB_PATH.exists():
            with self.ui.task('Собираю заглушку игры (один раз)…'):
                build_stub()
        return True

    def _choose(self, journal: Journal, only_games: bool) -> Game | None:
        query = self.ui.ask('Название игры или его часть (Enter — случайная новая)')
        if not query:
            pool = self.catalog.untried(journal, only_games)
            if not pool:
                self.ui.line('Новых игр в списке не осталось.', 'warn')
                return None
            return random.choice(pool)
        found = self.catalog.find(query)[:10]
        if not found:
            self.ui.line('Такой игры нет в списке Discord.', 'warn')
            return None
        for number, game in enumerate(found, 1):
            self.ui.line(f'  {self.ui.paint(str(number), "key")}  {game.name}')
        number = 1 if len(found) == 1 else self.ui.ask_int('Номер игры', 1)
        if not 1 <= number <= len(found):
            self.ui.line('Нет такого номера.', 'warn')
            return None
        return found[number - 1]

    def _run(self, game: Game, seconds: int, hidden: bool, journal: Journal, progress: str) -> Session:
        """Keep the stand-in running for the given time, then ask Discord's log what it was."""
        session = Session()
        name = shorten(game.name)
        discord_log = DiscordLog()
        standin = StandIn(game.id, game.name, game.exe)
        try:
            try:
                standin.start(hidden)
            except OSError as exc:
                log.warning('%s: не удалось запустить (%s)', name, exc)
                return session
            log.info('Запущено: %s', name)
            session.stop = self._wait(name, seconds, progress)
            alive = standin.alive()
        finally:
            standin.stop()
            self.ui.idle()
        time.sleep(LOG_DELAY)
        discord_log.read()
        detected = discord_log.recognised_as(game.id)
        append_history({'type': 'batch', 'seconds': seconds, 'games': [
            {'id': game.id, 'name': game.name, 'alive': alive,
             'seen': discord_log.seen(game.id), 'detected': detected}]})

        if not alive:
            log.warning('%s: процесс завершился раньше времени, игра не засчитана.', name)
        elif game.sure or detected == game.name:
            session.counted = True
            journal.add_played(game.id, game.name, seconds)
            log.info('Сыграно: %s, %s (в журнале %d)', name, clock(seconds), len(journal.played), extra={'ok': True})
        elif detected:
            session.mistaken = True
            journal.add_mistaken(game.id, detected)
            log.warning('%s: Discord принял её за «%s», не засчитана.', name, shorten(detected))
        else:
            log.warning('%s: Discord её не заметил, не засчитана.', name)
        return session

    def _wait(self, name: str, seconds: int, progress: str) -> bool:
        """Show the elapsed time until the session ends; returns True if Q was pressed."""
        stop = False
        started = time.monotonic()
        while (elapsed := time.monotonic() - started) < seconds:
            if not stop and self.ui.stop_pressed():
                stop = True
                self.ui.line('Остановка после этой партии (Ctrl+C — сразу).', 'warn')
            self.ui.status(f'{name}   {clock(int(elapsed))} / {clock(seconds)}   {progress}   Q — стоп после партии')
            time.sleep(0.2)
        return stop

    def _pause(self, seconds: int) -> bool:
        """Countdown between games; returns True if Q was pressed."""
        end = time.monotonic() + seconds
        try:
            while (left := end - time.monotonic()) > 0:
                if self.ui.stop_pressed():
                    return True
                self.ui.status(f'Следующая партия через {math.ceil(left)} с   Q — стоп')
                time.sleep(0.2)
        finally:
            self.ui.idle()
        return False
