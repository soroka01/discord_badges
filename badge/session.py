"""One game: start the stand-in, wait, ask Discord's log what it was, write the result down."""
from __future__ import annotations

import logging
import time
from enum import Enum, auto
from pathlib import Path

from .catalog import Game
from .console import Console
from .discord import DiscordLog
from .journal import History, Journal
from .standin import StandIn
from .text import clock, shorten

log = logging.getLogger(__name__)

POLL = 0.2
EXTRA_SECONDS = 8  # Discord looks at processes every 5 seconds: a short game may need a bit more
LOG_DELAY = 2  # Discord writes the end-of-game record right after the process exits


class Result(Enum):
    COUNTED = auto()
    MISTAKEN = auto()  # Discord took it for another game
    FAILED = auto()


class Session:
    def __init__(self, ui: Console, journal: Journal, history: History, log_path: Path, game: Game,
                 seconds: int, hidden: bool) -> None:
        self.ui = ui
        self.journal = journal
        self.history = history
        self.game = game
        self.seconds = seconds
        self.hidden = hidden
        self.name = shorten(game.name)
        self.stop_requested = False
        self._log = DiscordLog(log_path)

    def run(self, progress: str) -> Result:
        """Play the game; `progress` is shown in the status line."""
        game = self.game
        standin = StandIn(game.id, game.name, game.exe)
        try:
            standin.start(self.hidden)
            log.info('Запущено: %s', self.name)
            self._wait(progress)
            alive = standin.alive()
        except OSError as exc:
            log.warning('%s: не удалось запустить (%s)', self.name, exc)
            return Result.FAILED
        finally:
            standin.stop()
            self.ui.idle()
        time.sleep(LOG_DELAY)
        self._log.refresh()
        seen, detected = self._log.seen(game.id), self._log.recognised_as(game.id)
        self.history.add_session(game.id, game.name, self.seconds, alive, seen, detected)
        return self._judge(alive, seen, detected)

    def _wait(self, progress: str) -> None:
        started = time.monotonic()
        while (elapsed := time.monotonic() - started) < self.seconds or self._unnoticed(elapsed):
            if not self.stop_requested and self.ui.stop_pressed():
                self.stop_requested = True
                self.ui.line('Остановка после этой партии (Ctrl+C — сразу).', 'warn')
            self.ui.status(f'{self.name}   {clock(elapsed)} / {clock(self.seconds)}   {progress}'
                           '   Q — стоп после партии')
            time.sleep(POLL)

    def _unnoticed(self, elapsed: float) -> bool:
        """Time is up, but Discord has not looked at the processes yet."""
        if elapsed >= self.seconds + EXTRA_SECONDS:
            return False
        self._log.refresh()
        return self._log.seen(self.game.id) is False

    def _judge(self, alive: bool, seen: bool | None, detected: str | None) -> Result:
        game = self.game
        if not alive:
            log.warning('%s: процесс завершился раньше времени, игра не засчитана.', self.name)
            return Result.FAILED
        if detected == game.name or (game.sure and seen is not False):
            self.journal.add_played(game.id, game.name, self.seconds)
            log.info('Сыграно: %s, %s (в журнале %d)', self.name, clock(self.seconds), len(self.journal.played),
                     extra={'ok': True})
            return Result.COUNTED
        if detected:
            self.journal.add_mistaken(game.id, game.name, detected)
            log.warning('%s: Discord принял её за «%s», не засчитана.', self.name, shorten(detected))
            return Result.MISTAKEN
        log.warning('%s: Discord её не заметил, не засчитана.', self.name)
        return Result.FAILED
