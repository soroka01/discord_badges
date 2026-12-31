"""The menu: every action of the script starts here."""
from __future__ import annotations

import logging
import msvcrt
import random
import shutil
from collections.abc import Callable
from typing import NamedTuple

from .catalog import Catalog, Game
from .console import Console, ConsoleHandler
from .discord import find_discord_log
from .files import CONFIG_PATH, LOCK_PATH, PLAY_DIR
from .journal import History, Journal
from .player import Player
from .settings import OPTIONS, Option, Settings
from .text import plural, seconds_text

log = logging.getLogger(__name__)

EXIT_WORDS = {'0', 'q', 'exit', 'quit', 'в', 'выход'}
MAX_FOUND = 10


class MenuItem(NamedTuple):
    name: str
    hint: str
    action: Callable[[], None]


class App:
    def __init__(self, ui: Console) -> None:
        self.ui = ui
        self.settings = Settings.load()
        self.journal = Journal()
        self.history = History()
        self.catalog = Catalog(ui)
        self.player = Player(ui, self.catalog, self.journal, self.history)
        self.menu = {
            '1': MenuItem('Играть до цели', 'новые игры по очереди, пока не наберётся нужное число',
                          lambda: self.player.play_new(self.settings)),
            '2': MenuItem('Проверка на одной игре', 'запустить одну игру и посмотреть статус в Discord',
                          lambda: self.player.play_new(self.settings, limit=1)),
            '3': MenuItem('Настройки', 'число игр, время на игру, паузы', self.edit_settings),
            '4': MenuItem('Обновить список игр', 'заново скачать список Discord', self.catalog.refresh),
            '5': MenuItem('Сбросить журнал', 'забыть, какие игры уже сыграны', self.reset_journal),
            '6': MenuItem('Игра на заданное время', 'выбрать игру по названию: для заданий Quests и часов в играх',
                          self.play_chosen),
            '7': MenuItem('Записать счётчик значка', 'число из профиля: видно, сколько сыгранных игр засчитал сервер',
                          self.record_counter),
        }

    def run(self) -> None:
        if not CONFIG_PATH.exists():
            self.settings.save()
        self._attempt(self.catalog.games)
        while True:
            self.settings = Settings.load()  # the file may have been edited by hand
            self.show_menu()
            choice = self.ui.ask('Выберите действие').lower()
            if choice in EXIT_WORDS:
                return
            if choice in self.menu:
                self._attempt(self.menu[choice].action)
            else:
                self.ui.line('Нет такого пункта. Введите число из меню.', 'warn')

    def _attempt(self, action: Callable[[], object]) -> None:
        """Run a menu action; an error or Ctrl+C returns to the menu, the end of input closes the script."""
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

    # ----- screens ----------------------------------------------------------------------------

    def show_menu(self) -> None:
        ui, settings = self.ui, self.settings
        played, goal = len(self.journal.played), settings.games_to_play
        size = self.catalog.loaded()
        ui.title('Discord: значок «Разные игры»')
        if goal:
            ui.field('Сыграно', f'{played} из {goal}', 'ok' if played >= goal else None)
        else:
            ui.field('Сыграно', f'{played} из всех ({self.catalog.loaded(settings.only_games)})' if size else played)
        ui.field('На игру', f'{seconds_text(settings.seconds_per_game)}, пауза {seconds_text(settings.pause_seconds)}')
        ui.field('Список', f'{size} игр' if size else 'не загружен', None if size else 'warn')
        running = find_discord_log() is not None
        ui.field('Discord', 'запущен' if running else 'не запущен', None if running else 'warn')
        ui.line()
        for key, item in self.menu.items():
            ui.item(key, f'{item.name:<26}', item.hint)
        ui.item('0', 'Выход')

    def edit_settings(self) -> None:
        ui = self.ui
        while True:
            ui.title('Настройки')
            for number, option in enumerate(OPTIONS, 1):
                ui.item(number, f'{option.label:<16}{option.text(self.settings):<7}', option.hint)
            ui.item('0', 'Назад')
            answer = ui.ask('Что изменить')
            if not answer or answer.lower() in EXIT_WORDS:
                return
            if not answer.isdecimal() or not 1 <= int(answer) <= len(OPTIONS):
                ui.line('Нет такого пункта. Введите число из списка.', 'warn')
                continue
            self._change(OPTIONS[int(answer) - 1])

    def _change(self, option: Option) -> None:
        value = option.get(self.settings)
        if option.limits is None:
            value = not value
        else:
            low, high = option.limits
            value = self.ui.ask_int(f'{option.label} ({low}–{high})', value)
            if not low <= value <= high:
                self.ui.line(f'Нужно целое число от {low} до {high}.', 'warn')
                return
        option.set(self.settings, value)
        self.settings.save()

    # ----- actions ----------------------------------------------------------------------------

    def play_chosen(self) -> None:
        """One chosen game for a chosen time: for Quests that ask to play a game and for Game Time."""
        if not self.player.ready():
            return
        game = self._choose_game()
        if game is None:
            return
        minutes = self.ui.ask_int('Сколько минут играть', 15)
        if minutes:
            self.player.play_one(game, minutes * 60, self.settings.hidden_window)

    def _choose_game(self) -> Game | None:
        ui = self.ui
        query = ui.ask('Название игры или его часть (Enter — случайная новая)')
        if not query:
            new = self.catalog.untried(self.journal, self.settings.only_games)
            if not new:
                ui.line('Новых игр в списке не осталось.', 'warn')
                return None
            return random.choice(new)
        found = self.catalog.find(query)[:MAX_FOUND]
        if not found:
            ui.line('Такой игры нет в списке Discord.', 'warn')
            return None
        for number, game in enumerate(found, 1):
            ui.item(number, game.name)
        number = 1 if len(found) == 1 else ui.ask_int('Номер игры', 1)
        if not 1 <= number <= len(found):
            ui.line('Нет такого номера.', 'warn')
            return None
        return found[number - 1]

    def reset_journal(self) -> None:
        count = len(self.journal.played)
        if not count:
            self.ui.line('Журнал пуст.')
        elif self.ui.confirm(f'Забыть {plural(count, "сыгранную игру", "сыгранные игры", "сыгранных игр")}'):
            self.journal.reset()
            self.ui.line('Журнал очищен.', 'ok')

    def record_counter(self) -> None:
        """Compare the profile counter with what the script has played since the previous reading."""
        value = self.ui.ask_int('Сколько игр сейчас показывает значок в профиле (0 — отмена)', 0)
        if not value:
            return
        growth = self.history.add_counter(value)
        if growth is None:
            self.ui.line('Показание записано, следующее покажет прирост.', 'ok')
        else:
            self.ui.line(f'С прошлого показания ({growth.since}): значок {growth.counter:+d}, '
                         f'скрипт сыграл {growth.played}, по логу Discord увидел {growth.seen}.', 'ok')


def main() -> int:
    ui = Console()
    logging.basicConfig(level=logging.INFO, handlers=[ConsoleHandler(ui)])
    ui.set_title('Discord: разные игры')
    with open(LOCK_PATH, 'a+') as lock:  # two copies would play the same games
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            ui.line('Скрипт уже запущен в другом окне.', 'warn')
            return 1
        shutil.rmtree(PLAY_DIR, ignore_errors=True)
        PLAY_DIR.mkdir(exist_ok=True)
        try:
            App(ui).run()
        except (KeyboardInterrupt, EOFError):
            ui.line()
        finally:
            ui.idle()
            shutil.rmtree(PLAY_DIR, ignore_errors=True)
    return 0
