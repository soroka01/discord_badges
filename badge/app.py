"""The menu and the start-up of the script."""
from __future__ import annotations

import logging
import msvcrt
import shutil

from .catalog import Catalog
from .console import Console, ConsoleHandler, plural, seconds_text
from .discord import discord_running
from .player import Player
from .standin import PLAY_DIR
from .storage import (BASE, CONFIG_PATH, SETTINGS, STATE_PATH, Journal, append_history, load_config, read_history,
                      save_json)

log = logging.getLogger(__name__)

LOCK_PATH = BASE / '.lock'
EXIT_WORDS = {'0', 'q', 'exit', 'quit', 'в', 'выход'}


class App:
    def __init__(self, ui: Console) -> None:
        self.ui = ui
        self.config = load_config()
        self.catalog = Catalog(ui)
        self.player = Player(ui, self.catalog)
        self.menu = {
            '1': ('Играть до цели', 'новые игры по очереди, пока не наберётся нужное число',
                  lambda: self.player.play_new(self.config)),
            '2': ('Проверка на одной игре', 'запустить одну игру и посмотреть статус в Discord',
                  lambda: self.player.play_new(self.config, limit=1)),
            '3': ('Настройки', 'число игр, время на игру, паузы', self.edit_settings),
            '4': ('Обновить список игр', 'заново скачать список Discord', lambda: self.catalog.games(refresh=True)),
            '5': ('Сбросить журнал', 'забыть, какие игры уже сыграны', self.reset_journal),
            '6': ('Игра на заданное время', 'выбрать игру по названию: для заданий Quests и часов в играх',
                  lambda: self.player.play_chosen(self.config)),
            '7': ('Записать счётчик значка', 'число из профиля: видно, сколько сыгранных игр засчитал сервер',
                  self.record_counter),
        }

    def run(self) -> None:
        self._attempt(self.catalog.games)
        while True:
            self.config = load_config()
            self.show_menu()
            choice = self.ui.ask('Выберите действие').lower()
            if choice in EXIT_WORDS:
                return
            if choice in self.menu:
                self._attempt(self.menu[choice][2])
            else:
                self.ui.line('Нет такого пункта. Введите число из меню.', 'warn')

    def _attempt(self, action) -> None:
        """Run a menu action; an error or Ctrl+C returns to the menu."""
        try:
            action()
        except KeyboardInterrupt:
            self.ui.idle()
            self.ui.line('\nОстановлено.', 'warn')
        except EOFError:
            raise
        except Exception as exc:
            self.ui.idle()
            log.error('%s: %s', type(exc).__name__, exc)

    def show_menu(self) -> None:
        ui, config = self.ui, self.config
        played, goal = len(Journal().played), config['games_to_play']
        available = self.catalog.loaded(config['only_games'])
        running = discord_running()
        ui.title('Discord: значок «Разные игры»')
        if goal:
            ui.field('Сыграно', f'{played} из {goal}', 'ok' if played >= goal else None)
        else:
            ui.field('Сыграно', f'{played} из всех ({available})' if available else played)
        ui.field('На игру', f'{seconds_text(config["seconds_per_game"])}, '
                            f'пауза {seconds_text(config["pause_seconds"])}')
        size = self.catalog.loaded()
        ui.field('Список', f'{size} игр' if size else 'не загружен', None if size else 'warn')
        ui.field('Discord', {True: 'запущен', False: 'не запущен', None: 'не определён'}[running],
                 'warn' if running is False else None)
        ui.line()
        for key, (name, hint, _) in self.menu.items():
            ui.line(f'  {ui.paint(key, "key")}  {name:<26}{ui.paint(hint, "dim")}')
        ui.line(f'  {ui.paint("0", "key")}  Выход')

    def edit_settings(self) -> None:
        ui, config = self.ui, self.config
        while True:
            ui.title('Настройки')
            for number, setting in enumerate(SETTINGS, 1):
                value = config[setting.key]
                if setting.is_flag:
                    value = 'да' if value else 'нет'
                elif setting.key == 'games_to_play' and not value:
                    value = 'все'
                ui.line(f'  {ui.paint(str(number), "key")}  {setting.label:<16}{value!s:<7}'
                        f'{ui.paint(setting.hint, "dim")}')
            ui.line(f'  {ui.paint("0", "key")}  Назад')
            answer = ui.ask('Что изменить')
            if not answer or answer.lower() in EXIT_WORDS:
                return
            if not answer.isdecimal() or not 1 <= int(answer) <= len(SETTINGS):
                ui.line('Нет такого пункта. Введите число из списка.', 'warn')
                continue
            setting = SETTINGS[int(answer) - 1]
            if setting.is_flag:
                config[setting.key] = not config[setting.key]
            else:
                value = ui.ask_int(f'{setting.label} ({setting.low}–{setting.high})', config[setting.key])
                if not setting.low <= value <= setting.high:
                    ui.line(f'Нужно целое число от {setting.low} до {setting.high}.', 'warn')
                    continue
                config[setting.key] = value
            save_json(CONFIG_PATH, config)

    def reset_journal(self) -> None:
        count = len(Journal().played)
        if not count:
            self.ui.line('Журнал пуст.')
        elif self.ui.confirm(f'Забыть {count} {plural(count, "сыгранную игру", "сыгранные игры", "сыгранных игр")}'):
            STATE_PATH.unlink(missing_ok=True)
            self.ui.line('Журнал очищен.', 'ok')

    def record_counter(self) -> None:
        """Store the profile counter next to what the script has played since the previous reading."""
        value = self.ui.ask_int('Сколько игр сейчас показывает значок в профиле (0 — отмена)', 0)
        if not value:
            return
        history = read_history()
        append_history({'type': 'counter', 'value': value})
        previous = next((r for r in reversed(history) if r.get('type') == 'counter'), None)
        if previous is None:
            self.ui.line('Показание записано, следующее покажет прирост.', 'ok')
            return
        games = [game for r in history if r.get('type') == 'batch' and r['ts'] > previous['ts']
                 for game in r['games'] if game['alive']]
        seen = sum(1 for game in games if game['seen'] is not False)
        self.ui.line(f'С прошлого показания ({previous["at"]}): значок {value - previous["value"]:+d}, '
                     f'скрипт сыграл {len(games)}, по логу Discord увидел {seen}.', 'ok')


def acquire_lock():
    """Two copies would play the same games; returns None if another one is running."""
    handle = open(LOCK_PATH, 'a+')
    try:
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle


def main() -> int:
    ui = Console()
    logging.basicConfig(level=logging.INFO, handlers=[ConsoleHandler(ui)])
    ui.set_title('Discord: разные игры')
    lock = acquire_lock()
    if lock is None:
        ui.line('Скрипт уже запущен в другом окне.', 'warn')
        return 1
    shutil.rmtree(PLAY_DIR, ignore_errors=True)
    PLAY_DIR.mkdir(exist_ok=True)
    try:
        app = App(ui)
        if not CONFIG_PATH.exists():
            save_json(CONFIG_PATH, app.config)
        app.run()
    except (KeyboardInterrupt, EOFError):
        ui.line()
    finally:
        ui.idle()
        shutil.rmtree(PLAY_DIR, ignore_errors=True)
        lock.close()
    return 0
