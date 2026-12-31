"""Terminal UI: colours, one live status line, prompts and the Q hot key."""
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


def _enable_ansi() -> bool:
    kernel = ctypes.windll.kernel32
    handle = kernel.GetStdHandle(-11)
    mode = ctypes.c_uint32()
    if not kernel.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    return bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))


class Console:
    """Prints lines above a single live status line."""

    def __init__(self) -> None:
        self.tty = sys.stdout.isatty()
        self.color = self.tty and 'NO_COLOR' not in os.environ and _enable_ansi()
        self._status = ''
        self._shown = 0  # width of the status line on the screen, 0 if there is none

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

    def item(self, key: object, text: str, hint: str = '') -> None:
        """One numbered line of a menu or a list."""
        self.line(f'  {self.paint(str(key), "key")}  {text}{self.paint(hint, "dim") if hint else ""}')

    def status(self, text: str) -> None:
        """Show what is happening right now; the screen is touched only when the text changes."""
        if text != self._status:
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
