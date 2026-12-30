# DAS Keyboard

Version 1.0. A Material Design 3 Bengali input suite for Windows 10, built with Python and PySide6. DAS Keyboard reads bundled layout XML at runtime, types through a global keyboard hook, and presents a Material 3 floating toolbar, mode menu, converter, virtual layout viewer and settings dialog.

License: **GNU Affero General Public License, version 3 or later** (`AGPL-3.0-or-later`). See `LICENSE`.

## Material Design 3 interface

The full design notes and token mapping are in `docs/material3-design.md`.

- **Color roles:** semantic Material 3 Light and Dark schemes with primary, secondary, tertiary, error, surface, surface-container and outline tokens.
- **Typography:** system Roboto/Segoe UI fallback, bundled Noto Serif Bengali W94 as the default Unicode Bengali font, bundled Sthiti for Classic layout text, and a compact Material 3 type scale.
- **Shape:** `28 px` dialogs, `4 px` menus and outlined fields, full-round buttons, switches and connected button groups.
- **Elevation:** fully opaque tonal surfaces with soft Material 3 shadows. No glass, no blur, no translucency, no opacity control, no gradients and no glow.
- **Floating toolbar:** `406 x 46` visible surface inside a `430 x 70` shadow window, full-round `23 px` corners, `surface_container`, fixed `128 px` mode chip with a static 18 px chevron, logo, microphone voice typing button and five 36 px circular icon buttons with 22 px icons. Defaults flush to the top edge and snaps flush when dragged near the top. It stays permanently always-on-top, re-asserts its topmost z-order without activating or stealing focus, and has no hotkey hint below it. The smaller size and top docking intentionally override the M3 floating toolbar height and edge margins; the extra width fits the voice typing action while keeping the 46 px height. Empty pill space is drag-only and does not open the menu.
- **Mode menu:** baseline `280 px` Material 3 menu attached `4 px` below the pill badge with a 150 ms slide-down open animation and 100 ms close return, `4 px` corners, `48 px` rows, 24 px icons, 8 px divider spacing, tonal selected row and check icon. Keyboard support covers arrows, Home/End, Enter/Space, Escape and initial focus.
- **Converter:** capped `560 px` panel dialog with Text and Files tabs, outlined floating-label fields, filled primary action buttons, text footer actions and a shared Keep English words option. Text mode converts Classic ANSI to Unicode using the bundled `ansi2unicode` 1.0 library from the separate converter repository, with Keep English words and `⟦...⟧` markers for English spans. Files converts ANSI PDF and Word (`.docx`) inputs to Unicode PDF, Word, EPUB, Markdown or printable HTML in a background thread with bundled Noto Serif Bengali W94 fonts and no browser requirement. The output format uses an outlined M3 exposed dropdown with a floating label and an M3 menu popup with elevation, selected-row check icon, keyboard navigation and scrolling.
- **Voice typing:** non-activating microphone icon button in the pill with the accessible label `Start Voice Typing (Bengali)`. Click once to record and again to stop and transcribe offline with the bundled TinyASR `bn` model. The button switches to a tonal `Stop Voice Typing` state while recording and a tonal `Transcribing voice...` hourglass while recognizing. Output is inserted as Unicode text into the focused window through the existing `SendInput` worker. Audio devices refresh at the start of every recording, so a microphone connected or changed after launch is picked up without restarting the app. No waveform, no network, no animation.
- **Virtual layout viewer:** connected button group and tonal keyboard key cards rendered into a cached pixmap.
- **Settings:** `56 px` list rows, gear title icon, Material switch with a 200 ms M3 standard easing toggle animation, 56 px outlined hotkey dropdowns using the same M3 menu behavior as the pill mode selector, Light/Dark connected button group and a focusable About row.
- **Two schemes:** Material Dark and Material Light are switchable from Settings and persist in `settings.json`.
- **Branding:** the supplied bird logo is used on the floating toolbar, tray icon, window icon and executable/installer icon.
- **Accessibility:** custom controls expose keyboard focus, Tab order, Space/Enter activation, 3 px focus indicators and accessible names. The pill and menu remain non-activating and focus-safe while typing.
- **Motion:** all custom animations use shared Material 3 baseline duration and cubic-bezier tokens. Theme colors interpolate over 250 ms, hover states fade over 150 ms, switches and connected button groups use 200 ms standard easing, the mode chip blends colors without scaling, menus and dropdowns open in 150 ms and close in 100 ms, and dialogs fade and shift gently on enter and exit. When Windows client-area animations are disabled, spatial motion is skipped and transitions use a 100 ms fade. No waveforms or ambient animation.

Rendered captures for both schemes are in `docs/screenshots/`.

## Project structure

See `ARCHITECTURE.md` for the module map and data flow, and `CONTRIBUTING.md` for the development workflow.

- `main.py`: thin launcher for `das_keyboard.main`.
- `das_keyboard/`: application package.
  - `backend.py`: settings persistence, hook state and autostart coordination.
  - `engine.py`, `phonetic.py`, `layout.py`, `modes.py`: Bengali typing engines, layout XML parsing and mode metadata.
  - `global_hook.py`: low-level keyboard hook, hotkeys and batched `SendInput` worker.
  - `autostart.py`: per-user startup registration.
  - `converter_logic.py`: adapter around the bundled `ansi2unicode` submodule for text and PDF/DOCX conversion.
  - `voice.py`: offline Bengali voice capture and TinyASR runtime adapter.
  - `theme.py`, `paths.py`: Material 3 tokens, typography, icons and resource paths.
  - `app.py`, `main.py`: Qt controller, entry point and self-test.
  - `ui/`: `motion.py`, `buttons.py`, `controls.py`, `select.py`, `text_fields.py`, `dialogs.py`, `pill.py`, `mode_menu.py`, `converter.py`, `layout_viewer.py`, `settings.py`, `about.py`.
- `installer/`: per-user Windows installer and uninstaller logic, PySide6 Material 3 windows (`m3_ui.py`, `setup_ui.py`, `uninstall_ui.py`) and font registration helpers.
- `assets/`: bird logo, multi-size ICO, Sthiti fonts and bundled runtime layout XML.
- `vendor/`: `ansi2unicode` submodule (`ansi2unicode/`), TinyASR runtime and models (`tinyasr/`) and their license files.
- `scripts/bump_version.py`: advances the keyboard version by one step.
- `tests/`: 126 automated tests.
- `testdata/`: Bangla sample text used by the full-text test.
- `docs/`: Material 3 design notes and rendered screenshots.
- `DAS Keyboard.spec`, `installer/setup.spec`, `installer/uninstall.spec`: PyInstaller build definitions.

## Run

Use one line per command in xonsh.

```xonsh
.venv\Scripts\python.exe main.py
```

If `.venv` is missing or needs recreating:

```xonsh
py -3.15 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

If `vendor/ansi2unicode` is missing after cloning, initialize the submodule:

```xonsh
git submodule update --init --recursive
```

Run all tests:

```xonsh
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Modes, shortcuts and tray actions

- `Ctrl+Alt+B`: switch directly to **Classic** (`বা`).
- `Ctrl+Alt+V`: switch directly to **Unicode** (`ইউ`).
- `Ctrl+Alt+E`: switch directly to **English** (`English`).
- `Phonetic` is available from the mode menu and tray menu.
- Click the mode chip to open the Material 3 layout menu.
- Drag any empty toolbar area for native Windows dragging; clicking empty space does not open the menu.
- Click the minimize button to hide the toolbar into the system tray. The hook stays active from the tray icon.
- Click `[×]` to close DAS Keyboard completely and remove its tray icon.
- Single-click or double-click the tray icon restores the toolbar. Right-click the tray icon opens the tray menu.
- Every hotkey is configurable as a single letter in Settings. Duplicate letters are rejected.
- Click the microphone icon in the toolbar to start Bengali voice typing, speak, then click the stop icon. The transcript is typed into the app that still has focus. Voice typing uses the bundled offline TinyASR `bn` model and requires a working microphone.
- DAS Keyboard allows only one running instance per Windows session; launching it again exits before creating another toolbar or keyboard hook.

The toolbar uses `WindowDoesNotAcceptFocus`, `WA_ShowWithoutActivating`, `WindowStaysOnTopHint` and `Tool`. Showing, clicking, dragging, opening the menu and restoring the toolbar do not take Win32 foreground focus from the app you are typing in.

## Settings and registry

Settings are stored at `%LOCALAPPDATA%\DASKeyboard\settings.json`. Old DAS Keyboard settings files are migrated automatically, including old theme fields.

**Launch on System Startup** is off by default. Turning it on in Settings writes a single value `DASKeyboard` under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Turning it off removes that value. Uninstalling removes that startup entry and the Windows Startup Apps approval entry, and stops any DAS Keyboard process running from the installation folder.

The floating pill is always-on-top permanently and has no disable switch. A lightweight timer re-asserts `HWND_TOPMOST` without moving, sizing or activating the window, so it stays reachable for frequent mode changes without stealing typing focus.

## Performance work

- Material 3 surfaces are flat opaque/token-filled widgets with opaque blended hover and pressed colors. There is no blur compositing, no window or content opacity and no accent paint path. Only the soft drop shadow uses alpha outside the rounded shape.
- Dragging uses the native Windows move loop (`WM_NCLBUTTONDOWN` with `HTCAPTION`) and never runs region or theme sync while moving.
- The pill has no hotkey hint popup or extra tooltip window below it.
- The hook worker batches all actions from one key press into a single `SendInput` call.
- The hook callback only updates engine state and enqueues a small tuple; input injection happens on a worker thread.
- The virtual layout viewer renders each layout/theme/size once into a cached `QPixmap`.
- The converter debounces live text conversion by 110 ms. PDF/DOCX file conversion runs in a background thread, and PyMuPDF loads only when file conversion starts so startup is unaffected.
- Settings writes are debounced by 260 ms.
- Fonts, icons and tray icons are cached.
- Startup avoids heavy eager imports: layout XML uses a direct expat parser, the converter engine, bundled Sthiti fonts, NumPy, sounddevice and TinyASR load on first use, and tray/window icons load the prebuilt multi-size bird ICO. On this machine the packaged exe reaches its visible toolbar in about `277 ms` median warm and `375 ms` on the first launch after rebuild; source `pythonw` startup measures about `303 ms` median.
- Voice typing records raw mono 16 kHz audio locally, loads the 40 MB Bengali model only on first transcription, and reuses the loaded recognizer for later recordings.
- Mode switching avoids duplicate tray refreshes and repeated window icon writes; the rapid switch test averages `0.14 ms` per switch and `880` switches/sec including event processing.
- The layout viewer caches stable theme/layout pixmaps per size, so returning to a layout repaints from cache in about `0.62 ms` mean instead of re-rendering the key map at about `3.37 ms`.
- Theme animation updates label and dropdown colors through palettes and avoids repeated stylesheet re-polish; with converter, viewer and settings open, per-frame theme work drops from about `4.9 ms` to `1.27 ms`.
- Mode switch plus typing test completes `160` cycles with `25` keys per Bangla cycle at about `805` cycles/sec; a 12 ms mode-switch stress loop keeps heartbeat latency under `10 ms`.
- Fast drag test: average repaint about `0.95 ms`, 120 rapid steps with `114` moving samples, `361 x 90 px` window movement for `370 x 93 px` cursor movement. The difference is the drag threshold.
- MoveL typing waits briefly for physical Shift release before injecting Left/Right, preventing accidental Shift+Left selection.

## Packaged executable

The one-folder build is at `dist\DAS Keyboard\DAS Keyboard.exe`. Double-click the exe, or run:

```xonsh
import subprocess; subprocess.Popen([r"dist\DAS Keyboard\DAS Keyboard.exe"])
```

Run the self-test from xonsh:

```xonsh
.venv\Scripts\python.exe -c "import subprocess; raise SystemExit(subprocess.run([r'dist\DAS Keyboard\DAS Keyboard.exe', '--self-test', 'selftest.json']).returncode)"
```

Rebuild after changes:

```xonsh
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean "DAS Keyboard.spec"
```

Packaging requires `PyInstaller==6.22.3`, installed only in `.venv` through `requirements-build.txt`. Development linting uses `requirements-dev.txt` (pyflakes).

## Windows installer

The per-user installer is at `dist\DAS Keyboard Setup.exe` (about 172 MB, including the offline Bengali voice model) and uses the supplied bird logo as its executable and window icon. The setup and uninstaller windows use PySide6 Material 3 surfaces with enter, exit, button, checkbox, progress and error-dialog animations, replacing Tcl/Tk. Double-click it, or run from xonsh:

```xonsh
import subprocess; subprocess.Popen([r"dist\DAS Keyboard Setup.exe"])
```

It installs to `%LOCALAPPDATA%\Programs\DAS Keyboard` without administrator rights, copies the app, license and README (including the bundled voice model and runtime), creates a Start Menu shortcut and optional Desktop shortcut, registers an uninstall entry under HKCU, and runs `Uninstall.exe` when removed from Windows Settings. If an older copy is running from that install folder, setup closes it before replacing files. Setup also installs both font families into the per-user Windows font folder and registers them under HKCU: Sthiti for Classic ANSI output and Noto Serif Bengali W94 for Unicode Bengali text, making Noto Serif Bengali W94 selectable in other apps as well; the uninstaller removes those per-user font files and registry values. The app includes all runtime dependencies, including its bundled layout XML copies, so it works on a fresh PC and always uses those bundled layouts.

Rebuild the app package first, then the uninstaller, then the setup executable:

```xonsh
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean "DAS Keyboard.spec"
```

```xonsh
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath build_installer/dist_uninstaller --workpath build_installer/work_uninstaller installer/uninstall.spec
```

```xonsh
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --distpath dist --workpath build_installer/work_setup installer/setup.spec
```

The uninstaller and setup specs use `LICENSE`, `README.md`, `assets/das_bird.png` and `assets/das_keyboard.ico` beside the project files. For a non-destructive payload check, run:

```xonsh
import subprocess; raise SystemExit(subprocess.run([r"dist\DAS Keyboard Setup.exe", "--test-install", r"C:\Users\DAS\AppData\Local\Temp\das_install_check"]).returncode)
```

Both executables also accept `--smoke-test` to open the Material 3 window and close it automatically after its animation, without installing or uninstalling anything.

## Layout data and license notes

DAS Keyboard always uses the two bundled runtime layout XML files under `assets/layouts/`.

DAS Keyboard bundles the Sthiti font family under `assets/fonts/` for Classic layout rendering and Noto Serif Bengali W94 under `vendor/ansi2unicode/ansi2unicode/fonts/` for Unicode Bengali. The app registers both privately with Qt, with Noto Serif Bengali W94 as its default Unicode Bengali font. The installer also registers both families per-user for other Windows apps, and the uninstaller removes them. Other apps still choose their own default font, so select Noto Serif Bengali W94 in those apps if they do not pick it up automatically. Classic to Unicode text, PDF and DOCX conversion uses the `ansi2unicode` 1.0 library from the separate `vendor/ansi2unicode` git submodule (AGPL-3.0-or-later, Copyright Arnab Das) with its bundled Noto Serif Bengali W94 fonts under the SIL Open Font License 1.1; see `vendor/ansi2unicode/LICENSE` and `vendor/ansi2unicode/ansi2unicode/fonts/OFL.txt`. PDF output is generated directly with PyMuPDF and needs no browser. DAS Keyboard contains no license logic or key value.

## Converter submodule and versioning

The converter is maintained in the separate `ansi2unicode` repository and included here as the `vendor/ansi2unicode` git submodule. To plug in a converter update, pull or commit the changes in that repository, update the submodule pointer with `git -C vendor/ansi2unicode pull` and `git add vendor/ansi2unicode`, then rebuild the app.

Both DAS Keyboard and `ansi2unicode` start at version 1.0. Each code change advances the version by one step: 1.0 -> 1.1 -> ... -> 1.9 -> 2.0 -> 2.1 -> ... -> 2.9 -> 3.0. Documentation-only changes do not bump the version. Run `.venv\Scripts\python.exe scripts\bump_version.py` before committing a keyboard code change, and `python scripts/bump_version.py` in the converter repository before committing a converter code change. GitHub CI runs tests and lint on code changes only; changes limited to README, docs or license files do not trigger CI.

## Limits

- **Voice typing:** Requires a working Windows microphone input device. Recognition is offline and Bengali-only (TinyASR `bn`), can mishear fast speech or numbers, and should be proofread before sending. Voice typing is off until you click the microphone button.
- **UIPI:** Windows blocks normal processes from injecting input into elevated windows such as Task Manager, elevated terminals and UAC prompts. Run DAS Keyboard elevated only if you need that and accept the risk.
- **Antivirus:** Global keyboard hooks and `SendInput` can trigger Defender, SmartScreen or corporate security tools. The exe is unsigned. Only allow a build you made yourself.
- **Classic output:** Classic mode emits legacy ANSI codes. Select the bundled Sthiti font in the target app to read that output; the installer makes Sthiti available per-user.
- **File conversion:** Files converts ANSI PDF and `.docx` files to Unicode outputs using the bundled `ansi2unicode` library and fonts; no browser is needed. Use Keep English words or `⟦...⟧` markers for English text typed in Classic ANSI that should stay as typed. `ansi2unicode` is forward only (Classic ANSI to Unicode).
