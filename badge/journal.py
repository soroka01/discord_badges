"""What has been played: Journal decides what to skip, History keeps every session for comparison."""
from __future__ import annotations

import time
from dataclasses import dataclass

from .files import HISTORY_PATH, JOURNAL_PATH, JsonLines, now_text


class Journal:
    """Ids of games already tried, so that a restart never repeats them.

    `played` are the counted ones; `mistaken` are those Discord took for another game.
    """

    def __init__(self) -> None:
        self._lines = JsonLines(JOURNAL_PATH)
        self.played: set[str] = set()
        self.mistaken: set[str] = set()
        for record in self._lines:
            (self.mistaken if 'seen_as' in record else self.played).add(record['id'])

    def tried(self, app_id: str) -> bool:
        return app_id in self.played or app_id in self.mistaken

    def add_played(self, app_id: str, name: str, seconds: int) -> None:
        self.played.add(app_id)
        self._lines.append({'id': app_id, 'name': name, 'seconds': seconds, 'at': now_text()})

    def add_mistaken(self, app_id: str, name: str, seen_as: str) -> None:
        self.mistaken.add(app_id)
        self._lines.append({'id': app_id, 'name': name, 'seen_as': seen_as, 'at': now_text()})

    def reset(self) -> None:
        JOURNAL_PATH.unlink(missing_ok=True)
        self.played.clear()
        self.mistaken.clear()


@dataclass(frozen=True)
class Growth:
    """What changed since the previous reading of the profile counter."""
    since: str
    counter: int
    played: int
    seen: int


class History:
    """Every session and every reading of the profile counter."""

    def __init__(self) -> None:
        self._lines = JsonLines(HISTORY_PATH)

    def add_session(self, app_id: str, name: str, seconds: int, alive: bool, seen: bool | None,
                    detected: str | None) -> None:
        self._add('session', id=app_id, name=name, seconds=seconds, alive=alive, seen=seen, detected=detected)

    def add_counter(self, value: int) -> Growth | None:
        """Store a reading; returns the growth, or None for the very first one."""
        previous, played, seen = None, 0, 0
        for record in self._lines:
            if record['type'] == 'counter':
                previous, played, seen = record, 0, 0
            elif record['alive']:
                played += 1
                seen += record['seen'] is not False
        self._add('counter', value=value)
        return Growth(previous['at'], value - previous['value'], played, seen) if previous else None

    def _add(self, kind: str, **fields: object) -> None:
        self._lines.append({'ts': time.time(), 'at': now_text(), 'type': kind, **fields})
