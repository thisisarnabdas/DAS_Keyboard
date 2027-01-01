# Contributing

DAS Keyboard is licensed under the GNU Affero General Public License v3.0 or later.

## Development setup

Run from the repository root in xonsh:

```xonsh
git submodule update --init --recursive
py -3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe main.py
```

`vendor/ansi2unicode` is a git submodule pointing to the separate `ansi2unicode` converter repository. Initialize it before running or building; when the converter changes, update the submodule pointer and rebuild.

Run tests and static checks:

```xonsh
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m pyflakes das_keyboard tests installer main.py scripts
```

## Guidelines

- Keep core logic in `das_keyboard/` free of Qt imports where practical; Qt code belongs
  in `das_keyboard/ui/` or `das_keyboard/app.py`.
- Keep Material 3 tokens and shared paint helpers in `das_keyboard/theme.py`.
- Add or update tests in `tests/` for behavior changes.
- Preserve existing keyboard/IME and focus behavior when touching the pill or hook.
- Follow the license and attribution files under `vendor/` and `vendor/ansi2unicode/` for third-party code.

## Versioning and CI

Both DAS Keyboard and `ansi2unicode` start at version 1.0. Each GitHub release advances the version by one step from the last published tag:
1.0 -> 1.1 -> 1.2 -> ... -> 1.9 -> 2.0 -> 2.1 -> ... -> 2.9 -> 3.0.
Multiple local changes that are pushed together count as one increment. For example, after published 1.1, several local changes still release as 1.2, never 1.5 or 1.7. Keep the local version at that next single-step value and never skip a version number.

Documentation-only changes do not bump the version and do not trigger GitHub CI. Before committing a keyboard code change, run:

```xonsh
.venv\Scripts\python.exe scripts\bump_version.py
```

For converter code changes, run `python scripts/bump_version.py` in the `ansi2unicode` repository and update the keyboard submodule pointer.

GitHub Actions runs tests and pyflakes on Windows for code changes only; README, `docs/` and `LICENSE` changes are ignored by the workflow path filters.

## Packaging

See the README for the PyInstaller build order: app package, uninstaller, then setup
executable. Test the installed app from a clean temporary directory when changing
installer or resource lookup code.
