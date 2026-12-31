"""The Discord client: whether it runs and which games it has recognised."""
from __future__ import annotations

import ctypes
import os
import re
from ctypes import wintypes
from pathlib import Path

# process name -> its folder in %APPDATA%
CLIENTS = {'discord.exe': 'discord', 'discordptb.exe': 'discordptb', 'discordcanary.exe': 'discordcanary'}
TH32CS_SNAPPROCESS = 2


class _ProcessEntry(ctypes.Structure):
    """PROCESSENTRY32W."""
    _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD),
                ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                ('parent', wintypes.DWORD), ('priority', wintypes.LONG), ('flags', wintypes.DWORD),
                ('exe', wintypes.WCHAR * wintypes.MAX_PATH)]


_kernel = ctypes.WinDLL('kernel32', use_last_error=True)
_kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_kernel.Process32FirstW.argtypes = _kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def process_names() -> set[str]:
    """Lower-case names of all running programs (a system call, about 60 times faster than tasklist)."""
    snapshot = _kernel.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    names = set()
    entry = _ProcessEntry(size=ctypes.sizeof(_ProcessEntry))
    try:
        more = _kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.add(entry.exe.lower())
            more = _kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        _kernel.CloseHandle(snapshot)
    return names


def find_discord_log() -> Path | None:
    """Log file of the running Discord client, or None if Discord is not running."""
    running = process_names()
    for process, folder in CLIENTS.items():
        if process in running:
            return Path(os.environ['APPDATA'], folder, 'logs', 'renderer_js.log')
    return None


class DiscordLog:
    """The part of Discord's own log written since this object was created."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._data = b''
        try:
            self._offset = path.stat().st_size
            self.available = True
        except OSError:
            self._offset = 0
            self.available = False

    def refresh(self) -> None:
        """Read the new lines."""
        try:
            with open(self._path, 'rb') as handle:
                if handle.seek(0, os.SEEK_END) < self._offset:  # Discord has started a new file
                    self._offset = 0
                handle.seek(self._offset)
                data = handle.read()
        except OSError:  # being replaced right now
            return
        self._offset += len(data)
        self._data += data

    def seen(self, app_id: str) -> bool | None:
        """Whether Discord noticed the stand-in; None if there is no log to ask."""
        if not self.available:
            return None
        return f'/play/{app_id}/'.encode() in self._data or f'for game {app_id} '.encode() in self._data

    def recognised_as(self, app_id: str) -> str | None:
        """Name of the game Discord saw in the stand-in that ran from play/<app_id>/."""
        match = re.search(rf'visibleGame=(.*?) newPrimaryKey=\S.*?/play/{app_id}/'.encode(), self._data)
        name = match.group(1).decode('utf-8', 'replace') if match else 'null'
        return None if name == 'null' else name
