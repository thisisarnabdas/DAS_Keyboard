# DAS Keyboard: Material Design 3 UI Notes

References:
- https://m3.material.io/
- https://m3.material.io/foundations/desktop/overview
- https://m3.material.io/foundations/desktop/components
- https://m3.material.io/foundations/desktop/interaction
- https://m3.material.io/components

The notes were checked against the local Material 3 documentation cache served by `m3-docs-mcp` (262 pages, captured December 2026).

## Context

- Target: Windows desktop, pointer and physical keyboard.
- Screen: standard desktop rectangle.
- Design system: Material Design 3 baseline components with desktop interaction rules.
- Primary task: switch typing mode quickly, see the active mode, and reach tools.
- Locale: English UI with Bengali mode labels and Bengali typing content.

## Material 3 foundations applied

### Color roles

The UI uses semantic Material 3 roles only, not raw per-widget colors:

- Primary: `primary`, `on_primary`, `primary_container`, `on_primary_container`
- Secondary: `secondary`, `on_secondary`, `secondary_container`, `on_secondary_container`
- Tertiary: `tertiary`, `on_tertiary`, `tertiary_container`, `on_tertiary_container`
- Error: `error`, `on_error`, `error_container`, `on_error_container`
- Neutral surfaces: `surface`, `on_surface`, `surface_variant`, `on_surface_variant`
- Surface containers: `surface_container_lowest`, `low`, `container`, `high`, `highest`
- Outlines: `outline`, `outline_variant`
- Inverse: `inverse_surface`, `inverse_on_surface`, `inverse_primary`

Mode accents are mapped to tonal container roles:

- Classic: green container / on-container
- Unicode: blue container / on-container
- English: pink container / on-container

Both Light and Dark Material 3 schemes use the same token names. Default scheme is Dark; Settings switches between Light and Dark.

### Shape scale

- Extra small (`4 px`): menu container, menu rows, outlined text fields and outlined selects
- Small (`8 px`): mode chip, keyboard key cards, connected button group inner corners
- Medium (`12 px`): grouped panels and cards
- Large (`16 px`): reserved for larger contained surfaces
- Extra large (`28 px`): dialogs
- Full (`height / 2`): floating pill (`23 px`), buttons, switches, connected button group outer ends

### Typography

System fonts: Roboto if installed, then Segoe UI Variable, Segoe UI.
Unicode Bengali: bundled Noto Serif Bengali W94 Regular and Bold, registered privately with Qt as the default Unicode Bengali font for converter output, layout viewer keys and Bengali UI labels. System Noto Sans Bengali, Kalpurush or Nirmala UI remain only as fallback if the bundled font is missing.
Classic layout: bundled Sthiti Regular, Bold, Italic and Bold Italic TrueType fonts registered privately with Qt for Classic converter text and classic virtual layout keys.
The installer registers both Noto Serif Bengali W94 and Sthiti for the current user in `%LOCALAPPDATA%\Microsoft\Windows\Fonts` and `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts` for other apps, without administrator permission; the uninstaller removes both families.

Type roles used:

- Headline small: 24 px, regular (dialog titles)
- Title large: 22 px, regular
- Title medium: 16 px, medium
- Body large: 16 px, regular
- Body medium: 14 px, regular
- Label large: 14 px, medium
- Label medium: 12 px, medium
- Label small: 11 px, medium

### Elevation

- Floating pill: level 3 `surface_container` with soft shadow
- Menu popup: level 2 `surface_container` with soft shadow
- Dialogs: level 3 `surface_container_high` with soft shadow
- All visible surfaces, panels, menus, borders and controls are fully opaque; there is no translucency, glassmorphism, blur, gradients, glow or reflection
- Hover, focus and pressed states use opaque blended colors rather than alpha overlays
- Only the soft elevation drop shadow uses alpha outside the rounded shape
- No user-facing opacity setting: the pill, menu and dialogs always render at full opacity

### State layers

Opaque blended equivalents of the Material 3 state layers are used:

- Hover: 8 percent of the content color
- Focus: 10 percent, plus a 3 px `secondary` focus indicator
- Pressed: 10 percent
- Drag: not applicable to the static controls

## Components

- **Floating pill:** `406 x 46` visible surface in a `430 x 70` shadow window, full-round `23 px` corners, `surface_container`, drag grip, supplied bird mark, fixed `128 px` mode chip shifted right from the logo, microphone voice typing button and five 36 px icon buttons with 22 px icons. Defaults flush to the top edge and snaps flush when dragged near the top; clamping applies to the visible surface, not the transparent shadow margin. Permanently always-on-top; a timer re-asserts `HWND_TOPMOST` every 1.5 seconds with `SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOSIZE` so it stays reachable without taking focus. Kept smaller and top-flush at the owner's request, which intentionally overrides the M3 floating toolbar `64 dp` height and `16 dp` edge margin. No hotkey hint popup appears below the pill. Empty pill areas are drag-only, and clicking them does not open the layout menu. The microphone uses an icon button labelled `Start Voice Typing (Bengali)`, switching to a tonal `Stop Voice Typing` button and then a tonal `Transcribing voice...` hourglass state; it remains non-focusable and non-activating.
- **Icon buttons:** 40 px visual container with 24 px outlined icon. Dialog title bar buttons sit in 48 px targets with focus rings and Space/Enter activation. Pill buttons remain non-focusable so the toolbar stays focus-safe while typing. The voice typing button follows M3 toggle icon button behavior by switching to the filled tonal style while recording or transcribing.
- **Mode chip:** fixed `128 px` wide chip with a 32 px visual container inside a 44 px target, `8 px` corner, tonal mode container, static `18 px` trailing chevron. No waveform or moving indicator. Selected chip colors are semantic mode containers rather than standard filter chip tokens.
- **Menu:** baseline M3 menu, `280 px` wide, `4 px` corner, `48 px` items, `24 px` leading/check icons, `12 px` horizontal padding, `8 px` divider spacing, `surface_container`, elevation level 2. Positioned `4 px` below the pill badge and slides down `4 px` over 150 ms when opened, then returns over 100 ms when dismissed. No switches or direct actions live inside the menu, matching M3 menu guidance. Supports Up/Down/Home/End navigation, Enter/Space activation, Escape dismissal and a 3 px focus indicator that appears once keyboard navigation starts, so pointer-opened menus do not show a border on the first row. The pill/menu remain non-activating.
- **Dropdown menus:** exposed dropdown fields, including the Classic, Unicode and English hotkey selects, use the same M3 menu container, elevation, selected-row tonal state, check icon and dismissal logic as the pill layout menu. They share the same 4 px, 150 ms open slide-down and 100 ms close return, and dismiss on outside click, Escape, application deactivation or selection; clicking the trigger again closes the open menu.
- **Dialogs:** `560 px` maximum panel width (`600 px` window including shadow margin), `28 px` corner, `24 px` content padding, 24 px headline, 24 px `secondary` title icon, `16 px` title to body spacing, `8 px` action spacing, elevation level 3, initial focus on the first control, Tab navigation and Escape dismissal. Dialogs fade in while moving up `8 px` over 200 ms and fade out while moving down `4 px` over 150 ms. Converter and Layout Viewer stay non-modal utility windows rather than modal scrimmed dialogs or side sheets.
- **Converter tabs:** Text and Files use the connected button group. Text converts Classic ANSI to Unicode with Classic source and Unicode output fields plus Copy to Clipboard and Clear Text footer actions. Files adds multi-select file and output-folder pickers, a `64 px` outlined output format exposed dropdown with a floating label and an M3 menu popup (`4 px` corners, elevation level 2, `48 px` selected row with check icon, keyboard navigation and scrolling), background conversion status and an Open Output Folder action. Output formats are Automatic (DOCX to ODT), OpenDocument Text (`.odt`), Unicode PDF (`.pdf`) and Unicode Word (`.docx`). Keep English words is a shared `76 px` outlined field below both tabs, and `⟦...⟧` markers can keep spans in text input.
- **DOCX notice:** Material 3 basic modal dialog over a scrim inside the converter window with `28 px` corners, `24 px` padding, `440 px` panel width, `headline_small` headline, `body_medium` supporting text, an M3 checkbox, and two trailing text buttons (`Use ODT (Recommended)` and `Keep DOCX`). The scrim alpha and panel share the 200 ms enter and 150 ms exit dialog motion with the `8 px` lift and `4 px` exit offset. Escape, scrim click or closing the notice cancels the conversion. The window shows it when Unicode Word is chosen for a DOCX file unless a remembered `odt` or `docx` choice skips it.
- **About dialog:** Material 3 basic modal dialog over a scrim with `28 px` corners, `24 px` padding, 24 px headline, `body_medium` text and one primary text button (`OK`). Content is limited to `Copyright Arnab Das 2026` and `License: GNU Affero General Public License v3.0 or later`. The scrim alpha and panel share the 200 ms enter and 150 ms exit dialog motion. Escape, scrim click and OK dismiss it.
- **Buttons:** filled and text buttons use a 40 px visual pill in a 48 px target, 20 px leading icon, 8 percent hover and 10 percent focus/press state layers, 3 px focus ring and Space/Enter activation.
- **Text fields:** outlined text fields use a transparent container, `4 px` corner, `1 px` `outline_variant` outline, 3 px `primary` focus indicator, 16 px horizontal padding and a floating label. The hotkey dropdown uses a 44 px outlined select with a 24 px trailing chevron.
- **Connected button group:** replaces the segmented button for exclusive options: 40 px visual pills in a 48 px target, `2 px` gaps, full-round outer ends, `8 px` inner corners when unselected, `4 px` inner corners when pressed and full-round selected shape. Selected segments use `18 px` check icons and `secondary_container`. Keyboard: Tab focus, Left/Right/Up/Down move focus, Space/Enter selects; also hover and focus states.
- **Settings:** M3 list rows are `48 px` high with `16 px` horizontal padding and 24 px leading icons; hotkey rows are 48 px to fit the 44 px select. The startup switch follows the M3 Switch specs (52 x 32 track, 2 px unselected outline, 16/24/28 px handles, 16 px selected check icon, 40 px state layer, 64 x 48 target, 3 px focus ring offset 2 px outside the track). About row is a focusable 48 px list row with hover, focus and Space/Enter activation. There is no always-on-top setting because the pill is permanently topmost. Settings opens with focus on the dialog itself, so the startup switch shows no focus ring or halo until keyboard navigation begins.
- **Checkboxes:** M3 checkbox uses an 18 x 18 container with 2 px corners, a 2 px unselected outline, primary selected container, `on_primary` check icon, 40 px circular state layer with 8 percent hover and 10 percent press or focus, 48 px row target, `body_large` label at 48 px, and a 3 px `secondary` focus indicator offset from the box. The check mark animates over 200 ms with standard easing and hover animates over 150 ms with standard decelerate, falling back to a short fade under reduced motion.
- **Brand mark:** the supplied bird logo is used on the floating toolbar, tray icon, window icon and executable/installer icon. Tray icon no longer changes with mode or theme.

## Desktop interaction

- Pointer, keyboard and hover states are supported across dialogs, menus and settings. The pill stays non-focusable and non-activating by design, remains permanently topmost, and has no hotkey hint popup below it.
- The system tray menu opens from the tray icon; the mode menu opens from the mode chip.
- **Installer and uninstaller:** separate PySide6 setup and uninstaller windows use the Material 3 light color roles, type scale, `28 px` card corners, elevation level 3, filled and text buttons, animated checkboxes, outlined read-only field and linear progress indicators. Windows fade and move up `8 px` over 200 ms on entry and fade down `4 px` over 150 ms on exit; error dialogs use the same dialog transition; progress bars animate determinate changes and indeterminate sweeps. Reduced-motion settings replace spatial motion with 100 ms fades. Tcl/Tk is no longer used.
- Dialogs cap their widths and avoid full-width desktop controls; the converter fields use the capped dialog width.
- Every actionable control has an accessible name, and switches/selects pair with visible labels.
- Motion: shared Material 3 baseline tokens live in `das_keyboard/ui/motion.py`. Durations use short2 `100 ms`, short3 `150 ms`, short4 `200 ms` and medium1 `250 ms`; easing uses standard `cubic-bezier(0.2, 0, 0, 1)`, standard decelerate `cubic-bezier(0, 0, 0, 1)` and standard accelerate `cubic-bezier(0.3, 0, 1, 1)`. Theme switches interpolate colors over 250 ms with standard easing. Hover state layers fade over 150 ms with standard decelerate. Switch toggles use 200 ms standard easing with handle slide, size change, track blend and check icon fade. Connected button group selection and mode chip color changes use 200 ms standard easing, and the mode chip no longer scales. The mode menu and dropdown menus open with a 4 px, 150 ms slide-down and close with a 100 ms return. Dialogs and the About overlay fade and move 8 px up over 200 ms on entry, then fade and move 4 px down over 150 ms on exit. When Windows client-area animations are off (`SPI_GETCLIENTAREAANIMATION`), spatial motion is skipped and menus, dialogs and the About overlay use a 100 ms opacity fade. No waveforms or ambient animation.

## Architecture

- `das_keyboard/backend.py`: Qt-free logic.
- `das_keyboard/app.py`: Qt controller and theme switching.
- `das_keyboard/theme.py`: Material 3 tokens, type scale, icons, elevation and focus helper.
- `das_keyboard/ui/motion.py`: Material 3 duration and easing tokens plus reduced-motion detection.
- `das_keyboard/ui/controls.py`, `select.py`, `text_fields.py`, `dialogs.py`, `buttons.py`: reusable Material 3 controls and dialog shell.
- `das_keyboard/ui/pill.py`, `mode_menu.py`: floating toolbar and mode menu.
- `das_keyboard/ui/converter.py`, `docx_notice.py`, `layout_viewer.py`, `settings.py`, `about.py`: tool windows and modal notice overlays.
