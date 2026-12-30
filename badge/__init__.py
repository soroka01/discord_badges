"""Discord badge «Разные игры»: runs harmless stand-ins named like games Discord can detect.

Discord finds games by scanning running processes and matching the end of each process path
against the public list https://discord.com/api/v9/applications/detectable. It ignores console
programs and copies of Windows binaries and needs a real window, so the stand-in is a tiny WinForms
program whose window sits outside the screen.
"""
