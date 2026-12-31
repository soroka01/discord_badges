"""Settings from config.json. A new setting is a field of Settings plus a line in OPTIONS."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .files import CONFIG_PATH, read_json, save_json


@dataclass
class Settings:
    games_to_play: int = 100
    seconds_per_game: int = 60
    pause_seconds: int = 10
    hidden_window: bool = True
    only_games: bool = True

    @classmethod
    def load(cls) -> Settings:
        """Missing or wrong values fall back to defaults, numbers are moved into their range."""
        raw = read_json(CONFIG_PATH)
        settings = cls()
        if isinstance(raw, dict):
            for option in OPTIONS:
                value = raw.get(option.key)
                if type(value) is type(option.get(settings)):
                    option.set(settings, value)
        return settings

    def save(self) -> None:
        save_json(CONFIG_PATH, asdict(self))


@dataclass(frozen=True)
class Option:
    """How one setting is shown and limited; `limits` is None for a yes/no switch."""
    key: str
    label: str
    hint: str
    limits: tuple[int, int] | None = None

    def get(self, settings: Settings) -> int | bool:
        return getattr(settings, self.key)

    def set(self, settings: Settings, value: int | bool) -> None:
        if self.limits:
            low, high = self.limits
            value = min(max(value, low), high)
        setattr(settings, self.key, value)

    def text(self, settings: Settings) -> str:
        value = self.get(settings)
        if self.limits is None:
            return 'да' if value else 'нет'
        return 'все' if self.key == 'games_to_play' and not value else str(value)


OPTIONS = (
    Option('games_to_play', 'Игр всего',
           'сколько разных игр сыграть скриптом за всё время; 0 — все из списка Discord', (0, 100000)),
    Option('seconds_per_game', 'Секунд на игру', 'сколько игра остаётся запущенной', (5, 14400)),
    Option('pause_seconds', 'Пауза, секунд', 'между партиями игр', (0, 600)),
    Option('hidden_window', 'Окно за экраном', 'выключите, чтобы у каждой игры было видно маленькое окно'),
    Option('only_games', 'Только игры', 'пропускать программы без жанра в списке Discord'),
)
