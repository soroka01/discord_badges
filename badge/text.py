"""Numbers and durations as Russian text."""
from __future__ import annotations


def clock(seconds: float) -> str:
    """0:05, 12:30, 1:02:03."""
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f'{hours}:{minutes:02d}:{secs:02d}' if hours else f'{minutes}:{secs:02d}'


def long_clock(seconds: int) -> str:
    days, rest = divmod(seconds, 86400)
    return f'{days} сут {rest // 3600} ч' if days else clock(seconds)


def seconds_text(seconds: int) -> str:
    """5 с, 2 мин, 1 мин 5 с."""
    minutes, rest = divmod(seconds, 60)
    if not minutes:
        return f'{rest} с'
    return f'{minutes} мин {rest} с' if rest else f'{minutes} мин'


def plural(count: int, one: str, few: str, many: str) -> str:
    """1 игра, 2 игры, 5 игр."""
    if 11 <= count % 100 <= 14:
        word = many
    else:
        word = one if count % 10 == 1 else few if 2 <= count % 10 <= 4 else many
    return f'{count} {word}'


def games_text(count: int) -> str:
    return plural(count, 'игра', 'игры', 'игр')


def shorten(text: str, limit: int = 40) -> str:
    text = ' '.join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'
