# Architecture

DAS Keyboard is a Windows desktop application split into a Qt-free core, a PySide6 user
interface, and a small set of external tools and packaging files.

## Entry points

- `main.py` is the source launcher. It delegates to `das_keyboard.main`.
- `das_keyboard/main.py` creates the Qt application, registers bundled fonts, builds
  `DASKeyboardApp`, starts the keyboard hook and runs the event loop. It also implements
  `--self-test`.
- `installer/setup_app.py` is the installer entry point and filesystem/registry logic.
- `installer/uninstall_app.py` is the uninstaller entry point and cleanup logic.
- `installer/setup_ui.py` and `installer/uninstall_ui.py` are the PySide6 Material 3 setup and uninstaller windows, built from the shared widgets and animated window base in `installer/m3_ui.py`.

## Application layers

### Core (`das_keyboard/`, no Qt imports except `theme.py` and `app.py`)

| Module | Responsibility |
|---|---|
| `backend.py` | Settings dataclass and JSON persistence, hook ownership, hotkey state. |
| `engine.py` | Stateful DAS Keyboard typing engine: key mappings, Juk rules, delay/caret actions. |
| `layout.py` | Runtime layout XML discovery and parsing (expat), including bundled fallback. |
| `modes.py` | Mode keys, labels, menu order and hotkey display strings. |
| `global_hook.py` | Win32 low-level keyboard hook and batched `SendInput` worker. |
| `autostart.py` | `HKCU\...\Run` registration helpers. |
| `single_instance.py` | Windows named mutex guard that exits a second app launch before any UI or hook starts. |
| `converter_logic.py` | Forward text and PDF/DOCX/ODT file conversion adapter around the bundled `ansi2unicode` submodule. |
| `voice.py` | Offline Bengali microphone capture and TinyASR `bn` recognition. |
| `paths.py` | Bundled resource path resolution for source and frozen builds. |
| `theme.py` | Material 3 color schemes, typography, icons, elevation and tray icon helpers. |
| `app.py` | Qt controller: owns windows, tray, theme animation, placement and hotkeys. |
| `main.py` | Startup wiring and self-test. |

### User interface (`das_keyboard/ui/`)

| Module | Contents |
|---|---|
| `motion.py` | Material 3 duration and easing tokens, cubic-bezier helpers and Windows reduced-motion detection. |
| `buttons.py` | Logo, title icons, icon buttons, text/action buttons and filled buttons. |
| `controls.py` | Material 3 switch, checkbox, mode badge and connected button group. |
| `select.py` | Material 3 exposed dropdown field and menu popup. |
| `text_fields.py` | Material 3 outlined text editing field. |
| `dialogs.py` | Frameless dialog shell and draggable title bar. |
| `pill.py` | Floating toolbar pill and native dragging. |
| `mode_menu.py` | Material 3 mode menu popup. |
| `converter.py` | Classic to Unicode text converter and PDF/Word file converter window. |
| `docx_notice.py` | Material 3 basic modal notice shown before keeping a Word document as DOCX. |
| `layout_viewer.py` | Cached virtual keyboard layout viewer. |
| `settings.py` | Settings window and hotkey/about rows. |
| `about.py` | Material 3 About dialog. |
| `helpers.py` | Shared palette helper for labels. |

### Data and assets

- `assets/fonts/`: bundled Sthiti font family for Classic layout text.
- `vendor/ansi2unicode/ansi2unicode/fonts/`: bundled Noto Serif Bengali W94 family, default Unicode Bengali font in the app and embedded in converter output; fonts are packaged at `ansi2unicode/fonts/` in frozen builds.
- `assets/layouts/`: bundled runtime layout XML files; the app always loads these and does
  not check external layout folders.
- `assets/das_bird.png`, `assets/das_keyboard.ico`: supplied bird branding.
- `vendor/`: `ansi2unicode` separate repository mounted as the `vendor/ansi2unicode` git submodule (with Noto Serif Bengali W94 fonts and OFL license), TinyASR runtime/models (`vendor/tinyasr/`) and licenses. The installer registers both Sthiti and Noto Serif Bengali W94 for the current user in `%LOCALAPPDATA%\Microsoft\Windows\Fonts` and `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts`; the uninstaller removes both families.
- `installer/`: installer and uninstaller logic, shared PySide6 Material 3 installer UI widgets and per-user font registration helpers.
- `tests/`: unittest suite; run with `python -m unittest discover -s tests -v`.

## Runtime data flow

1. `GlobalDASKEYHook` receives key events on its hook thread.
2. The active `TypingEngine` turns a key into text and caret actions.
3. Actions are batched and sent by the hook worker through `SendInput`.
4. Mode changes are queued on `hook.events` and drained by `DASKeyboardApp`, which updates
   the pill, menu, tray and saved settings.

The converter runs text conversion synchronously with a 110 ms debounce. PDF/DOCX file
conversion runs in a background thread, and the `vendor/ansi2unicode` submodule library and
PyMuPDF load only when needed. The file picker accepts multiple files; the worker converts
them one at a time and reports per-file progress plus partial failures. Word input defaults
to ODT output, written as an ODF 1.2 package with embedded W94 fonts. PDF, DOCX and ODT are
the only output formats. Choosing Unicode Word when a DOCX file is selected opens the
Material 3 notice first; the Remember my choice checkbox stores `docx_choice` as `odt`,
`docx` or empty (ask) in `settings.json`.

Voice typing refreshes PortAudio and selects the default microphone through
`sounddevice` at the start of each recording, so hot-plugged devices do not require an
app restart. It captures mono 16 kHz float32 audio. Stopping a recording starts a worker that lazily loads
`vendor/tinyasr/tinyasr.dll`, `models/bn.tzf` and `models/silero_vad.onnx`, transcribes
with the `bn` language code, and queues Unicode text for `GlobalDASKEYHook.type_text`.
The pill button remains non-activating, so the transcript is inserted into the window
that still has focus.

All custom motion uses the shared tokens in `das_keyboard/ui/motion.py`. Menus and
dropdowns animate open and close, dialogs and the About overlay animate enter and exit,
and selection controls use 200 ms standard easing. When Windows client-area animations
are disabled, spatial motion is skipped and transitions fall back to a short opacity
fade.
