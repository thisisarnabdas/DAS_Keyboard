# SPDX-License-Identifier: AGPL-3.0-or-later
"""DAS Keyboard entry point and self-test.

Run with:
    .venv\\Scripts\\python.exe main.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from .app import DASKeyboardApp
from .backend import APP_NAME, APP_VERSION
from .engine import TypingEngine
from .layout import default_layouts_dir, load_classic_layout, load_unicode_layout
from .single_instance import SingleInstanceGuard
from .theme import (
    bn_family,
    bn_font,
    classic_font,
    get_theme,
    has_bird_asset,
    register_bundled_fonts,
)
from .ui.pill import PillWindow
from .voice import voice_self_test


def run_self_test(report_path: str | None = None) -> int:
    """Validate layouts, engines, converter, voice and pill flags."""

    report: dict = {
        "ok": False,
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": sys.executable,
        "version": APP_VERSION,
    }
    try:
        layouts_dir = default_layouts_dir()
        report["layouts_dir"] = str(layouts_dir)
        unicode_layout = load_unicode_layout(layouts_dir)
        classic_layout = load_classic_layout(layouts_dir)

        engine = TypingEngine(unicode_layout)
        for vk in (ord("C"), ord("J"), ord("F")):
            engine.feed(vk)
        report["unicode_keys"] = len(unicode_layout.keys)
        report["unicode_juks"] = len(unicode_layout.juks)
        report["classic_keys"] = len(classic_layout.keys)
        report["classic_juks"] = len(classic_layout.juks)
        report["sample"] = engine.text

        classic_engine = TypingEngine(classic_layout)
        classic_engine.feed(71)
        classic_engine.feed(70)
        report["classic_sample"] = classic_engine.text

        from .converter_logic import to_unicode

        converted = to_unicode("Avwg evsjvq Mvb MvB, evsjv Avgvi fvlv")
        report["converter_ok"] = bool(
            converted == "আমি বাংলায় গান গাই, বাংলা আমার ভাষা"
            and to_unicode("wbwØ©avq") == "নির্দ্বিধায়"
        )
        app = QApplication.instance() or QApplication([APP_NAME, "--self-test"])
        register_bundled_fonts()
        report["qt_platform"] = app.platformName()
        report["tray_available"] = bool(QSystemTrayIcon.isSystemTrayAvailable())
        report["classic_font_ok"] = bool(
            classic_font(16).family() == "Sthiti"
            and "Sthiti" in QFontDatabase.families()
        )
        report["unicode_font_ok"] = bool(
            bn_family() == "Noto Serif Bengali W94"
            and bn_font(17).family() == "Noto Serif Bengali W94"
            and "Noto Serif Bengali W94" in QFontDatabase.families()
        )
        report["voice_ok"] = voice_self_test()
        try:
            import tempfile
            import zipfile

            from .converter_logic import convert_file_ui
            from .paths import ansi2unicode_fonts_dir

            font_dir = ansi2unicode_fonts_dir()
            fonts_ok = all(
                (font_dir / name).is_file()
                for name in (
                    "NotoSerifBengaliW94-Regular.ttf",
                    "NotoSerifBengaliW94-Bold.ttf",
                    "NotoSerifBengaliW94Digits-Regular.ttf",
                    "NotoSerifBengaliW94Digits-Bold.ttf",
                )
            )
            with tempfile.TemporaryDirectory(prefix="das_selftest_") as temp_dir:
                temp_root = Path(temp_dir)
                sample = temp_root / "sample.docx"
                document = (
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:body><w:p><w:r><w:rPr><w:rFonts w:ascii="SutonnyMJ" w:hAnsi="SutonnyMJ"/>'
                    '<w:sz w:val="24"/></w:rPr><w:t>DNA wbwØ©avq</w:t></w:r></w:p></w:body>'
                    "</w:document>"
                )
                with zipfile.ZipFile(sample, "w", zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr("word/document.xml", document)
                    archive.writestr(
                        "[Content_Types].xml",
                        '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                        '<Default Extension="xml" ContentType="application/xml"/>'
                        '<Override PartName="/word/document.xml" '
                        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                        "</Types>",
                    )
                    archive.writestr(
                        "_rels/.rels",
                        '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        '<Relationship Id="rId1" '
                        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                        'Target="word/document.xml"/></Relationships>',
                    )
                    archive.writestr(
                        "word/_rels/document.xml.rels",
                        '<?xml version="1.0"?><Relationships '
                        'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>',
                    )
                written = convert_file_ui(
                    sample,
                    temp_root / "out",
                    output_format="pdf",
                    keep_words="DNA",
                )
                import pymupdf

                with pymupdf.open(written["pdf"]) as pdf:
                    pdf_text = "".join(page.get_text() for page in pdf)
                odt_written = convert_file_ui(
                    sample,
                    temp_root / "odt_out",
                    keep_words="DNA",
                )
                odt_ok = False
                if list(odt_written) == ["odt"]:
                    with zipfile.ZipFile(odt_written["odt"]) as odt:
                        odt_xml = odt.read("content.xml").decode("utf-8")
                        odt_ok = bool(
                            odt.read("mimetype")
                            == b"application/vnd.oasis.opendocument.text"
                            and "DNA" in odt_xml
                            and "নির্দ্বিধায়" in odt_xml
                        )
                report["odt_converter_ok"] = odt_ok
                report["file_converter_ok"] = bool(
                    fonts_ok
                    and "DNA" in pdf_text
                    and "নির্দ্বিধায়" in pdf_text
                    and odt_ok
                )
        except Exception as exc:
            report["file_converter_ok"] = False
            report["file_converter_error"] = f"{type(exc).__name__}: {exc}"

        theme = get_theme()
        pill = PillWindow(theme, "classic")
        flags = pill.windowFlags()
        flags_ok = bool(
            flags & Qt.WindowType.WindowStaysOnTopHint
            and flags & Qt.WindowType.WindowDoesNotAcceptFocus
            and flags & Qt.WindowType.FramelessWindowHint
            and flags & Qt.WindowType.Tool
            and pill.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            and pill.focusPolicy() == Qt.FocusPolicy.NoFocus
            and pill.width() == 430
            and pill.height() == 70
            and not hasattr(pill, "hint")
        )
        pill.set_mode("unicode")
        flags_ok = flags_ok and pill.badge.mode() == "unicode"
        pill.deleteLater()
        report["pill_flags_ok"] = flags_ok
        report["bird_asset_ok"] = has_bird_asset()
        app.processEvents()

        report["ok"] = bool(
            engine.text == "কো"
            and classic_engine.text == "Av"
            and len(unicode_layout.keys) == 41
            and len(unicode_layout.juks) == 35
            and len(classic_layout.keys) == 34
            and len(classic_layout.juks) == 431
            and report["converter_ok"]
            and flags_ok
            and report["bird_asset_ok"]
            and report["classic_font_ok"]
            and report["unicode_font_ok"]
            and report["file_converter_ok"]
            and report["voice_ok"]
        )
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"

    if report_path:
        Path(report_path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return 0 if report["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--self-test":
        return run_self_test(args[1] if len(args) > 1 else None)

    guard = SingleInstanceGuard()
    if not guard.acquire():
        return 0
    try:
        app = QApplication(sys.argv if argv is None else argv)
        app.setApplicationName(APP_NAME)
        app.setApplicationDisplayName(APP_NAME)
        app.setOrganizationName("DAS")
        app.setQuitOnLastWindowClosed(False)
        app.setStyle("Fusion")

        controller = DASKeyboardApp(app)
        try:
            controller.start()
        except Exception as exc:
            QMessageBox.critical(
                None,
                APP_NAME,
                f"Could not start the global keyboard hook.\n\n{exc}",
            )
            controller.shutdown()
            return 1

        return app.exec()
    finally:
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
