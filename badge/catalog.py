"""The public list of games Discord can detect, and the choice of one executable name per game."""
from __future__ import annotations

import http.client
import json
import logging
import re
import time
import urllib.request
from dataclasses import dataclass

from .console import Console
from .standin import PLAY_DIR
from .storage import BASE, Journal, read_json, save_json

log = logging.getLogger(__name__)

CATALOG_PATH = BASE / 'catalog.json'
DETECTABLE_URL = 'https://discord.com/api/v9/applications/detectable'
MAX_AGE = 7 * 86400
MAX_PATH_LEN = 240

BAD_CHARS = re.compile(r'[<>:"|?*\\\x00-\x1f]')
RESERVED = re.compile(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$', re.IGNORECASE)


@dataclass(frozen=True)
class Game:
    id: str
    name: str
    exe: str
    themed: bool
    sure: bool  # False: another app may claim this path, trust only the name in Discord's log


def fetch_catalog() -> list[dict]:
    request = urllib.request.Request(DETECTABLE_URL, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(request, timeout=60) as response:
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


def valid_path(name: str) -> bool:
    """The name comes from the network: it must stay inside its folder and be a legal Windows path."""
    return not any(not part or part in ('.', '..') or BAD_CHARS.search(part)
                   or part.endswith((' ', '.')) or RESERVED.match(part) for part in name.split('/'))


def build_games(catalog: list[dict]) -> list[Game]:
    """One executable per app, preferably one that no other app can claim.

    Discord takes the most specific path (treason/hl2.exe is Treason although hl2.exe belongs to another game),
    so contested names are worth a try too: they come with sure=False.
    """
    owners: dict[str, set[str]] = {}
    for app in catalog:
        for name in app['exes']:
            owners.setdefault(name, set()).add(app['id'])

    def unambiguous(app_id: str, name: str) -> bool:
        parts = name.split('/')
        return all(owners.get('/'.join(parts[i:]), {app_id}) == {app_id} for i in range(len(parts)))

    games = []
    for app in catalog:
        names = [name for name in sorted(app['exes'], key=lambda n: (not n.endswith('.exe'), len(n)))
                 if valid_path(name) and len(str(PLAY_DIR / app['id'] / name)) <= MAX_PATH_LEN]
        if not names:
            continue
        clear = next((name for name in names if unambiguous(app['id'], name)), None)
        exe = clear or max(names, key=lambda n: (len(owners[n]) == 1, n.count('/')))
        games.append(Game(app['id'], app['name'], exe, app['themed'], clear is not None))
    return games


class Catalog:
    """Games from catalog.json, downloaded again once a week."""

    def __init__(self, ui: Console) -> None:
        self.ui = ui
        self._games: list[Game] = []

    def games(self, refresh: bool = False) -> list[Game]:
        if refresh or not self._games:
            self._games = build_games(self._load(refresh))
        return self._games

    def loaded(self, only_games: bool = False) -> int:
        """How many games are in memory; never touches the network."""
        return sum(1 for game in self._games if game.themed or not only_games)

    def untried(self, journal: Journal, only_games: bool) -> list[Game]:
        return [game for game in self.games() if not journal.tried(game.id) and (game.themed or not only_games)]

    def find(self, query: str) -> list[Game]:
        words = query.lower().split()
        found = [game for game in self.games() if all(word in game.name.lower() for word in words)]
        return sorted(found, key=lambda game: (len(game.name), game.name))

    def _load(self, refresh: bool) -> list[dict]:
        cached = read_json(CATALOG_PATH)
        if cached and not refresh and time.time() - CATALOG_PATH.stat().st_mtime < MAX_AGE:
            return cached
        try:
            with self.ui.task('Загружаю список игр Discord…'):
                catalog = fetch_catalog()
        except (OSError, ValueError, http.client.HTTPException) as exc:
            if not cached:
                raise
            log.warning('Не удалось обновить список игр (%s), использую сохранённый.', exc)
            return cached
        save_json(CATALOG_PATH, catalog)
        return catalog
