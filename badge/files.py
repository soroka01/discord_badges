"""Where every file of the script lives, and how JSON is read and written."""
from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE / 'config.json'
JOURNAL_PATH = BASE / 'journal.jsonl'
HISTORY_PATH = BASE / 'history.jsonl'
CATALOG_PATH = BASE / 'catalog.json'
LOCK_PATH = BASE / '.lock'
STUB_PATH = BASE / 'stub.exe'
PLAY_DIR = BASE / 'play'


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


class JsonLines:
    """A file that only grows: one JSON object per line, so saving costs the same however long it is."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, record: dict) -> None:
        with open(self.path, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + '\n')

    def __iter__(self) -> Iterator[dict]:
        try:
            handle = open(self.path, encoding='utf-8', errors='replace')
        except FileNotFoundError:
            return
        with handle:
            for line in handle:
                try:
                    yield json.loads(line)
                except ValueError:  # a line cut off by a crash
                    pass
