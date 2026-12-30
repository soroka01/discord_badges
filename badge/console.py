"""Terminal UI: colours, one live status line, prompts, the Q hot key and text helpers."""
from __future__ import annotations

import ctypes
import logging
import msvcrt
import os
import shutil
import sys
import time
from contextlib import contextmanager

RESET = '\x1b[0m'
STYLES = {'dim': '\x1b[90m', 'ok': '\x1b[32m', 'warn': '\x1b[33m', 'error': '\x1b[31m',
          'title': '\x1b[1;36m', 'key': '\x1b[1;33m', 'bold': '\x1b[1m'}
STOP_KEYS = {'q', 'й'}  # the same key on a Russian keyboard layout


def clock(seconds: float) -> str:
    """0:05, 12:30, 1:02:03."""
    seconds = max(0, int(seconds + 0.5))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f'{hours}:{minutes:02d}:{secs:02d}' if hours else f'{minutes}:{secs:02d}'


def long_clock(seconds: float) -> str:
    days, rest = divmod(int(seconds), 86400)
    return f'{days} сут {rest // 3600} ч' if days else clock(seconds)


def seconds_text(seconds: int) -> str:
    """5 с, 2 мин, 1 мин 5 с."""
    minutes, rest = divmod(seconds, 60)
    parts = [f'{minutes} мин'] if minutes else []
    if rest or not minutes:
        parts.append(f'{rest} с')
    return ' '.join(parts)


def plural(count: int, one: str, few: str, many: str) -> str:
    """Russian plural form: 1 игра, 2 игры, 5 игр."""
    if 11 <= count % 100 <= 14:
        return many
    return one if count % 10 == 1 else few if 2 <= count % 10 <= 4 else many


def games_text(count: int) -> str:
    return f'{count} {plural(count, "игра", "игры", "игр")}'


def shorten(text: str, limit: int = 40) -> str:
    text = ' '.join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def _enable_ansi() -> bool:
    kernel = ctypes.windll.kernel32
    handle = kernel.GetStdHandle(-11)
    mode = ctypes.c_uint32()
    return bool(kernel.GetConsoleMode(handle, ctypes.byref(mode)) and kernel.SetConsoleMode(handle, mode.value | 0x0004))


class Console:
    """Prints lines above a single live status line."""

    def __init__(self) -> None:
        self.tty = sys.stdout.isatty()
        self.color = self.tty and 'NO_COLOR' not in os.environ and _enable_ansi()
        self._status = ''
        self._shown = 0

    def paint(self, text: str, style: str | None) -> str:
        return f'{STYLES[style]}{text}{RESET}' if style and self.color else text

    def set_title(self, text: str) -> None:
        if self.tty:
            ctypes.windll.kernel32.SetConsoleTitleW(text)

    # ----- output ---------------------------------------------------------------------------

    def line(self, text: str = '', style: str | None = None) -> None:
        self._clear()
        self._write(self.paint(text, style) + '\n')
        self._draw()

    def title(self, text: str) -> None:
        self.line()
        self.line(text, 'title')
        self.line('─' * min(len(text), 72), 'dim')

    def field(self, label: str, value: object, style: str | None = None) -> None:
        self.line(f'  {self.paint(f"{label:<12}", "dim")}{self.paint(str(value), style)}')

    def status(self, text: str) -> None:
        """Show what is happening right now; replaces the previous status line."""
        self._status = text
        self._draw()

    def idle(self) -> None:
        self._status = ''
        self._clear()

    @contextmanager
    def task(self, text: str):
        """Status line for the duration of a block."""
        self.status(text)
        try:
            yield
        finally:
            self.idle()

    def _draw(self) -> None:
        if not self._status or not self.tty:
            return
        width = max(shutil.get_terminal_size((100, 24)).columns - 1, 20)
        text = f'  {self._status}'
        if len(text) > width:
            text = text[:width - 1] + '…'
        self._write('\r' + self.paint(text, 'dim') + ' ' * (self._shown - len(text)))
        self._shown = len(text)

    def _clear(self) -> None:
        if self._shown:
            self._write('\r' + ' ' * self._shown + '\r')
        self._shown = 0

    @staticmethod
    def _write(text: str) -> None:
        encoding = sys.stdout.encoding or 'utf-8'
        sys.stdout.write(text.encode(encoding, 'replace').decode(encoding))
        sys.stdout.flush()

    # ----- input ----------------------------------------------------------------------------

    def ask(self, prompt: str, default: object = '') -> str:
        self.idle()
        suffix = f' [{default}]' if default != '' else ''
        return input(f'{self.paint(prompt, "bold")}{suffix}: ').strip() or str(default)

    def ask_int(self, prompt: str, default: int) -> int:
        while True:
            answer = self.ask(prompt, default)
            if answer.isdecimal():
                return int(answer)
            self.line('  Нужно целое число 0 или больше.', 'warn')

    def confirm(self, prompt: str) -> bool:
        return self.ask(f'{prompt} (д/Н)').lower() in {'д', 'да', 'y', 'yes', '1'}

    @staticmethod
    def stop_pressed() -> bool:
        """True if Q was pressed since the last call; never blocks."""
        if not msvcrt.kbhit():
            return False
        char = msvcrt.getwch()
        if char in ('\x00', '\xe0'):  # function or arrow key: discard its second code
            msvcrt.getwch()
            return False
        return char.lower() in STOP_KEYS


class ConsoleHandler(logging.Handler):
    """Shows INFO+ records as `HH:MM:SS message`; warnings and errors are coloured."""

    def __init__(self, console: Console) -> None:
        super().__init__(logging.INFO)
        self.console = console

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR:
            style, tag = 'error', 'ОШИБКА: '
        elif record.levelno >= logging.WARNING:
            style, tag = 'warn', 'Внимание: '
        else:
            style, tag = ('ok' if getattr(record, 'ok', False) else None), ''
        stamp = time.strftime('%H:%M:%S', time.localtime(record.created))
        self.console.line(f'{stamp}  {tag}{record.getMessage()}', style)
