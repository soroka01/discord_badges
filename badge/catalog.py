"""The public list of games Discord can detect, and the choice of one executable name per game."""
from __future__ import annotations

import json
import logging
import re
import time
from collections import defaultdict
from dataclasses import dataclass

from .console import Console
from .files import CATALOG_PATH, PLAY_DIR, read_json, save_json
from .journal import Journal

log = logging.getLogger(__name__)

DETECTABLE_URL = 'https://discord.com/api/v9/applications/detectable'
MAX_AGE = 7 * 86400
MAX_PATH_LEN = 240

# One part of a path that is empty, made of dots, ends with a dot or space, has illegal characters or is a device.
BAD_PART = re.compile(r'$|.*[ .]$|.*[<>:"|?*\\\x00-\x1f]|(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)',
                      re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True, slots=True)
class Game:
    id: str
    name: str
    exe: str
    themed: bool
    sure: bool  # False: another app may claim this path, trust only the name in Discord's log


def fetch_catalog() -> list[dict]:
    from urllib.request import Request, urlopen  # slow to import and needed once a week

    request = Request(DETECTABLE_URL, headers={'User-Agent': 'Mozilla/5.0'})
    with urlopen(request, timeout=60) as response:
        apps = json.load(response)
    catalog = []
    for app in apps:
        exes = sorted({e['name'].lstrip('>').lower().replace('\\', '/')
                       for e in app.get('executables', [])
                       if e.get('os') == 'win32' and not e.get('is_launcher') and e.get('name')})
        if exes:
            catalog.append({'id': str(app['id']), 'name': app.get('name') or str(app['id']),
                            'themed': bool(app.get('themes')), 'exes': exes})
    return catalog


class ExeChooser:
    """Picks the path under which Discord will most likely recognise a game.

    Discord takes the most specific path (treason/hl2.exe is Treason although hl2.exe belongs to another game),
    so names that other apps claim too are worth a try: such games come with sure=False.
    """

    def __init__(self, catalog: list[dict]) -> None:
        self._owners: dict[str, set[str]] = defaultdict(set)
        for app in catalog:
            for name in app['exes']:
                self._owners[name].add(app['id'])
        self._room = MAX_PATH_LEN - len(str(PLAY_DIR)) - 2  # two separators around the id

    def choose(self, app: dict) -> Game | None:
        app_id = app['id']
        names = [name for name in app['exes'] if len(app_id) + len(name) <= self._room and self._valid(name)]
        if not names:
            return None
        names.sort(key=lambda name: (not name.endswith('.exe'), len(name)))
        clear = next((name for name in names if self._only_owner(app_id, name)), None)
        exe = clear or max(names, key=lambda name: (len(self._owners[name]) == 1, name.count('/')))
        return Game(app_id, app['name'], exe, app['themed'], clear is not None)

    @staticmethod
    def _valid(name: str) -> bool:
        """The name comes from the network: it must stay inside its folder and be a legal Windows path."""
        return not any(BAD_PART.match(part) for part in name.split('/'))

    def _only_owner(self, app_id: str, name: str) -> bool:
        """True if no other app claims this path or its tail."""
        while True:
            if self._owners.get(name, {app_id}) != {app_id}:
                return False
            _, slash, name = name.partition('/')
            if not slash:
                return True


class Catalog:
    """Games from catalog.json, downloaded again once a week."""

    def __init__(self, ui: Console) -> None:
        self._ui = ui
        self._games: list[Game] = []

    def games(self) -> list[Game]:
        if not self._games:
            self._load(refresh=False)
        return self._games

    def refresh(self) -> None:
        self._load(refresh=True)

    def loaded(self, only_games: bool = False) -> int:
        """How many games are in memory; never touches the network."""
        return sum(game.themed or not only_games for game in self._games)

    def untried(self, journal: Journal, only_games: bool) -> list[Game]:
        return [game for game in self.games() if (game.themed or not only_games) and not journal.tried(game.id)]

    def find(self, query: str) -> list[Game]:
        """Games whose names contain every word of the query, the shortest names first."""
        words = query.lower().split()
        found = [game for game in self.games() if all(word in game.name.lower() for word in words)]
        return sorted(found, key=lambda game: (len(game.name), game.name))

    def _load(self, refresh: bool) -> None:
        catalog = self._read(refresh)
        chooser = ExeChooser(catalog)
        self._games = [game for app in catalog if (game := chooser.choose(app))]

    def _read(self, refresh: bool) -> list[dict]:
        cached = read_json(CATALOG_PATH)
        if cached and not refresh and time.time() - CATALOG_PATH.stat().st_mtime < MAX_AGE:
            return cached
        from http.client import HTTPException

        try:
            with self._ui.task('Загружаю список игр Discord…'):
                catalog = fetch_catalog()
        except (OSError, ValueError, HTTPException) as exc:
            if not cached:
                raise
            log.warning('Не удалось обновить список игр (%s), использую сохранённый.', exc)
            return cached
        save_json(CATALOG_PATH, catalog)
        return catalog
