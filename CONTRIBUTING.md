# Contributing

DAS Keyboard is licensed under the GNU Affero General Public License v3.0 or later.

## Development setup

Run from the repository root in xonsh:

```xonsh
py -3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe main.py
```

Run tests and static checks:

```xonsh
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m pyflakes das_keyboard tests installer main.py
```

## Guidelines

- Keep core logic in `das_keyboard/` free of Qt imports where practical; Qt code belongs
  in `das_keyboard/ui/` or `das_keyboard/app.py`.
- Keep Material 3 tokens and shared paint helpers in `das_keyboard/theme.py`.
- Add or update tests in `tests/` for behavior changes.
- Preserve existing keyboard/IME and focus behavior when touching the pill or hook.
- Follow the license and attribution files under `vendor/` for third-party code.

## Packaging

See the README for the PyInstaller build order: app package, uninstaller, then setup
executable. Test the installed app from a clean temporary directory when changing
installer or resource lookup code.
