"""What the Discord client is doing: whether it runs and which games it has recognised."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .standin import CREATE_NO_WINDOW

LOG_PATH = Path(os.environ.get('APPDATA', '')) / 'discord' / 'logs' / 'renderer_js.log'
PROCESSES = ('discord.exe', 'discordptb.exe', 'discordcanary.exe')


def discord_running() -> bool | None:
    """True/False, or None when the process list cannot be read."""
    try:
        result = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=20, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    output = result.stdout.lower()
    return any(f'"{name}"' in output for name in PROCESSES)


class DiscordLog:
    """The part of Discord's own log written since this object was created."""

    def __init__(self) -> None:
        try:
            self._offset = LOG_PATH.stat().st_size
        except OSError:
            self._offset = -1
        self._text: str | None = None

    def read(self) -> None:
        """Load the new lines; they stay unknown if the log is missing or was rotated."""
        if self._offset < 0:
            return
        try:
            with open(LOG_PATH, 'rb') as handle:
                if handle.seek(0, 2) >= self._offset:
                    handle.seek(self._offset)
                    self._text = handle.read().decode('utf-8', 'replace')
        except OSError:
            pass

    def seen(self, app_id: str) -> bool | None:
        """Whether Discord noticed the stand-in; None if unknown."""
        if self._text is None:
            return None
        return f'/play/{app_id}/' in self._text or f'for game {app_id} ' in self._text

    def recognised_as(self, app_id: str) -> str | None:
        """Name of the game Discord saw in the stand-in that ran from play/<app_id>/."""
        match = re.search(rf'visibleGame=(.*?) newPrimaryKey=\S.*?/play/{app_id}/', self._text or '')
        return match.group(1) if match and match.group(1) != 'null' else None
