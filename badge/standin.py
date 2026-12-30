"""The stand-in: a tiny windowed program started under the path of a real game."""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from .storage import BASE

PLAY_DIR = BASE / 'play'
STUB_PATH = BASE / 'stub.exe'
CREATE_NO_WINDOW = 0x08000000

# C# 5 (csc of .NET 4.x). The window takes no focus, is absent from the taskbar and closes when the parent dies.
STUB_SOURCE = r'''
using System;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;

class StubForm : Form
{
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams
    {
        get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000; return p; }
    }
}

static class Stub
{
    [STAThread]
    static void Main(string[] args)
    {
        Process parent;
        try { parent = Process.GetProcessById(int.Parse(args[0])); } catch (Exception) { return; }
        StubForm form = new StubForm();
        form.Text = args[1];
        form.ShowInTaskbar = false;
        form.Width = 220;
        form.Height = 90;
        form.StartPosition = FormStartPosition.Manual;
        form.Location = args[2] == "shown" ? new Point(80, 80) : new Point(-32000, -32000);
        Timer timer = new Timer();
        timer.Interval = 1000;
        timer.Tick += delegate
        {
            try { if (parent.HasExited) Application.Exit(); } catch (Exception) { Application.Exit(); }
        };
        timer.Start();
        Application.Run(form);
    }
}
'''


def find_csc() -> Path:
    windows = Path(os.environ.get('SystemRoot', r'C:\Windows'))
    for folder in ('Framework64', 'Framework'):
        csc = windows / 'Microsoft.NET' / folder / 'v4.0.30319' / 'csc.exe'
        if csc.exists():
            return csc
    raise FileNotFoundError('не найден csc.exe из .NET Framework 4 (входит в Windows 10)')


def build_stub() -> None:
    """Compile stub.exe; every stand-in is a copy of it."""
    source = PLAY_DIR / 'stub.cs'
    source.write_text(STUB_SOURCE, encoding='ascii')
    try:
        result = subprocess.run([str(find_csc()), '/nologo', '/target:winexe', f'/out:{STUB_PATH}',
                                 '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll', str(source)],
                                capture_output=True, text=True, encoding='utf-8', errors='replace',
                                timeout=120, creationflags=CREATE_NO_WINDOW)
    finally:
        source.unlink(missing_ok=True)
    if result.returncode != 0 or not STUB_PATH.exists():
        STUB_PATH.unlink(missing_ok=True)
        raise RuntimeError(f'не удалось собрать заглушку: {(result.stdout or result.stderr)[:200]}')


class StandIn:
    """A copy of stub.exe at play/<app id>/<exe>, removed after use."""

    def __init__(self, app_id: str, name: str, exe: str) -> None:
        self.name = name
        self.dir = PLAY_DIR / app_id
        self.path = self.dir / exe
        self.proc: subprocess.Popen | None = None

    def start(self, hidden: bool) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(STUB_PATH, self.path)
        self.proc = subprocess.Popen([str(self.path), str(os.getpid()), self.name, 'hidden' if hidden else 'shown'],
                                     cwd=str(PLAY_DIR), creationflags=CREATE_NO_WINDOW)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        for _ in range(10):  # Windows keeps the file busy for a moment after the process dies
            try:
                shutil.rmtree(self.dir)
                return
            except FileNotFoundError:
                return
            except OSError:
                time.sleep(0.3)
