"""Files next to the script: settings, the journal of played games and the history of sessions."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import NamedTuple

BASE = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE / 'config.json'
STATE_PATH = BASE / 'state.json'
HISTORY_PATH = BASE / 'history.jsonl'


class Setting(NamedTuple):
    key: str
    label: str
    default: int | bool
    low: int
    high: int
    hint: str

    @property
    def is_flag(self) -> bool:
        return isinstance(self.default, bool)


SETTINGS = (
    Setting('games_to_play', 'Игр всего', 100, 0, 100000,
            'сколько разных игр сыграть скриптом за всё время; 0 — все из списка Discord'),
    Setting('seconds_per_game', 'Секунд на игру', 60, 5, 14400, 'сколько игра остаётся запущенной'),
    Setting('pause_seconds', 'Пауза, секунд', 10, 0, 600, 'между партиями игр'),
    Setting('hidden_window', 'Окно за экраном', True, 0, 1,
            'выключите, чтобы у каждой игры было видно маленькое окно'),
    Setting('only_games', 'Только игры', True, 0, 1, 'пропускать программы без жанра в списке Discord'),
)


def now_text() -> str:
    return time.strftime('%d.%m.%y %H:%M:%S')


def read_json(path: Path) -> object:
    """Parsed file, or None if it is missing or broken."""
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def save_json(path: Path, data: object) -> None:
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temp, path)


def load_config() -> dict:
    """Settings from config.json; missing or wrong values fall back to defaults, numbers are clamped."""
    raw = read_json(CONFIG_PATH)
    if not isinstance(raw, dict):
        raw = {}
    config = {}
    for setting in SETTINGS:
        value = raw.get(setting.key)
        if type(value) is not type(setting.default):
            value = setting.default
        config[setting.key] = value if setting.is_flag else min(max(value, setting.low), setting.high)
    return config


class Journal:
    """Games already tried, so that a restart never repeats them.

    `played` are the counted ones; `mistaken` are those Discord took for another game (id -> that game).
    """

    def __init__(self) -> None:
        data = read_json(STATE_PATH)
        if not isinstance(data, dict):
            data = {}
        self.played: dict[str, dict] = self._section(data, 'played')
        self.mistaken: dict[str, str] = self._section(data, 'mistaken')

    @staticmethod
    def _section(data: dict, key: str) -> dict:
        return data[key] if isinstance(data.get(key), dict) else {}

    def tried(self, app_id: str) -> bool:
        return app_id in self.played or app_id in self.mistaken

    def add_played(self, app_id: str, name: str, seconds: int) -> None:
        entry = self.played.setdefault(app_id, {'name': name, 'seconds': 0})
        entry['at'] = now_text()
        entry['seconds'] = entry.get('seconds', 0) + seconds
        self._save()

    def add_mistaken(self, app_id: str, seen_as: str) -> None:
        self.mistaken[app_id] = seen_as
        self._save()

    def _save(self) -> None:
        save_json(STATE_PATH, {'played': self.played, 'mistaken': self.mistaken})


def append_history(record: dict) -> None:
    """One JSON line per session or counter reading; never rewritten."""
    record = {'ts': time.time(), 'at': now_text(), **record}
    with open(HISTORY_PATH, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + '\n')


def read_history() -> list[dict]:
    records = []
    try:
        lines = HISTORY_PATH.read_text(encoding='utf-8').splitlines()
    except OSError:
        return records
    for line in lines:
        try:
            records.append(json.loads(line))
        except ValueError:  # a line cut off by a crash
            pass
    return records
