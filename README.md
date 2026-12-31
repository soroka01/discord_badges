# 🎮 Discord Badges

> Console script for the Discord "Game Variety" badge: it starts harmless stand-in windows that Discord detects as real games, one after another.

🌐 **Language / Язык:** [English](README.md) · [Русский](README_RU.md)

![Python](https://img.shields.io/badge/python-3.14-blue?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![C#](https://img.shields.io/badge/stand--in-C%23%20WinForms-512BD4?logo=dotnet&logoColor=white)
![Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6)
![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue)

## 📌 Overview

Discord counts how many different games it has seen running on your PC and shows the number in the "Game Variety" badge. The script takes the public list of detectable games, copies a tiny window program to the path of each game and keeps it running for a few seconds. No games are downloaded, and the script never asks for your Discord token or password. It is controlled from a console menu, in Russian only.

> [!WARNING]
> Faking game activity is a grey area of the Discord rules. Nobody can promise that your account or badge will not be affected. Use it at your own risk.

> [!NOTE]
> The badge ranks end at 100 different games. After that only the number in the profile grows.

## ✨ Features

- **No repeats:** every counted game goes to a journal, and a restart continues with the ones that are left.
- **Checked against Discord's own log:** a game Discord did not notice is not counted and stays in the queue. When a file name belongs to several games, the game is counted only if Discord named exactly that one; games it takes for another are remembered and not tried again.
- **Out of the way:** the stand-in window sits outside the screen, takes no focus and has no taskbar button.
- **Cleans up:** the copy is deleted after each game. If the script is killed, the stand-in closes itself within about a second.
- **One chosen game for a set time:** pick a game by name and the number of minutes, for example for Discord Quests.
- **Counter log:** type in the number from your profile and see how it compares with what the script has played.
- **Standard library only:** nothing to install except Python.

## 🏗️ How it works

```mermaid
flowchart TD
    A["Public list of detectable games"] --> B["One file name per game"]
    B --> C["stub.exe copied to play/ID/path-of-the-game"]
    C --> D["Discord scans processes and sees the game"]
    D --> E["Script reads Discord's log"]
    E --> F["Journal: counted or taken for another game"]
```

Discord compares the end of a process path with its list and usually takes the most specific match: `treason/hl2.exe` is Treason, although `hl2.exe` belongs to another game. It ignores console programs, windowless programs and copies of Windows tools, so the stand-in is a small WinForms program with a real window. The script compiles it on the first run with `csc.exe`, which ships with Windows.

Games run one at a time, because Discord registers only one of several games running together.

## 🚀 Quick start

### Requirements

- Windows 10 or 11 with .NET Framework 4 (included in the system).
- Python 3. Tested on 3.14.
- The Discord desktop app, running, with game activity sharing turned on.

### Installation

```powershell
git clone https://github.com/soroka01/discord_badges.git
cd discord_badges
```

### Run

1. Double-click `start.bat`. The first run creates `.venv`, `config.json` and downloads the list of games.
2. Press `2` and Enter to play one game. Its name should appear in your Discord status for the time of the session.
3. Press `1` and Enter to play until the goal: 100 games, 60 seconds each, with a 10-second pause. This takes about two hours.

`Q` stops after the current game, `Ctrl+C` stops at once and the unfinished game is not counted. `stop.bat` stops the script from outside.

## 🕹️ Menu

| Key | Action |
| --- | --- |
| `1` | Play new games until the goal |
| `2` | Play one new game as a check |
| `3` | Settings |
| `4` | Download the list of games again |
| `5` | Clear the journal: games will repeat, and Discord counts only different ones |
| `6` | Play a chosen game for a set number of minutes |
| `7` | Record the number shown in the profile badge |
| `0` | Exit |

## ⚙️ Configuration

Settings are changed in menu item `3` and stored in `config.json`. A missing or wrong value is replaced with the default, a number outside the range is moved to its edge.

| Key | Default | Range | Meaning |
| --- | --- | --- | --- |
| `games_to_play` | `100` | 0–100000 | How many different games to play in total; `0` means the whole list |
| `seconds_per_game` | `60` | 5–14400 | How long each game stays running; up to 8 seconds more if Discord has not noticed it yet |
| `pause_seconds` | `10` | 0–600 | Pause between games |
| `hidden_window` | `true` | | Keep the window outside the screen |
| `only_games` | `true` | | Skip entries that have no genre in the Discord list |

In the author's runs, sessions of 5 seconds with a 2-second pause were counted too.

## 📁 Files

| File | Contents |
| --- | --- |
| `config.json` | Settings |
| `journal.jsonl` | Journal: counted games and those taken for another game |
| `history.jsonl` | Every session and every recorded counter value |
| `catalog.json` | List of games, refreshed once a week |
| `stub.exe` | The compiled stand-in |
| `play/` | Temporary copies, removed after each game |

The script creates all of them next to itself, and `.gitignore` keeps them out of the repository.

## 🗂️ Project structure

```text
discord_games.py     entry point
start.bat, stop.bat  start and stop
badge/
  app.py             menu, settings screen, single-instance lock
  player.py          queue of games: goal, pauses, stopping
  session.py         one game: start, wait, decide whether it counts
  catalog.py         list of games and the choice of a file name
  standin.py         stub.exe source, start and clean-up
  discord.py         Discord process and its log
  journal.py         journal of played games, history, counter readings
  settings.py        settings, their limits and labels
  files.py           paths of all files, JSON reading and writing
  console.py         colours, status line, prompts
  text.py            durations and plurals
```

## 🛠️ Troubleshooting

- **The counter in the profile does not change.** The server updates it late: in the author's runs, about once a day and sometimes with a longer delay. Restart Discord completely and check again the next day.
- **"Discord не запущен"** (Discord is not running). Start the desktop app; the browser version does not detect games.
- **"Discord её не заметил"** (Discord did not notice it). Check that activity sharing is on in the Discord settings. The game stays in the queue and will be tried again.
- **"Discord принял её за…"** (Discord took it for another game). Both games use the same file name. The script skips this one from now on.
- **"не найден csc.exe"** (csc.exe not found). Turn on .NET Framework 4 in Windows features.
- **"Скрипт уже запущен в другом окне"** (already running in another window). Close the other window or run `stop.bat`.

## 🔒 Security & privacy

- The only network request is the download of the public list from `discord.com`, without signing in.
- The script reads new lines of Discord's local log `renderer_js.log` to see which game was detected. Nothing is sent anywhere.
- File names from the list are checked before use, so a copy cannot be written outside `play/`.

## ⚠️ Limitations

- Discord decides what to count, and its rules may change. In the author's runs about 10,300 games were played and the badge showed 9,757.
- Several dozen games cannot be told apart from others by file name, so they cannot be counted this way.
- With Discord PTB and Canary the script reads the log of that client; this has not been tested.
- Windows only.

This project is not affiliated with Discord. Game names belong to their owners.

## 📄 License

[GNU GPL v3.0](LICENSE)

## 💬 Support

You can [fork the repository](https://github.com/soroka01/discord_badges/fork) and adapt it for yourself. If the project was useful, leave a [Star](https://github.com/soroka01/discord_badges).

---

with love ❤️
