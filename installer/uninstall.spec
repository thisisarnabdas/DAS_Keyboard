# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the DAS Keyboard uninstaller (one-file).

import os
from pathlib import Path

root = Path(os.getcwd()).resolve()

a = Analysis(
    [str(root / "installer" / "uninstall_app.py")],
    pathex=[str(root), str(root / "installer")],
    binaries=[],
    datas=[
        (str(root / "assets" / "das_bird.png"), "assets"),
        (str(root / "assets" / "das_keyboard.ico"), "assets"),
    ],
    hiddenimports=["uninstall_ui", "m3_ui"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

_DROP_BIN_PREFIXES = (
    "PySide6/Qt6OpenGL.dll",
    "PySide6/Qt6Pdf.dll",
    "PySide6/Qt6Qml.dll",
    "PySide6/Qt6QmlMeta.dll",
    "PySide6/Qt6QmlModels.dll",
    "PySide6/Qt6QmlWorkerScript.dll",
    "PySide6/Qt6Quick.dll",
    "PySide6/Qt6Svg.dll",
    "PySide6/Qt6VirtualKeyboard.dll",
    "PySide6/Qt6Network.dll",
    "PySide6/QtNetwork.pyd",
    "PySide6/Qt6OpenGLWidgets.dll",
    "PySide6/opengl32sw.dll",
    "PySide6/libcrypto-3.dll",
    "PySide6/libssl-3.dll",
    "PySide6/plugins/imageformats/",
    "PySide6/plugins/iconengines/",
    "PySide6/plugins/generic/",
    "PySide6/plugins/networkinformation/",
    "PySide6/plugins/platforminputcontexts/",
    "PySide6/plugins/tls/",
    "PySide6/plugins/platforms/qdirect2d.dll",
    "PySide6/plugins/platforms/qminimal.dll",
    "PySide6/plugins/platforms/qoffscreen.dll",
    "PySide6/translations/",
)


def _keep(entry):
    name = entry[0].replace(chr(92), "/")
    return not name.startswith(_DROP_BIN_PREFIXES)


a.binaries = [entry for entry in a.binaries if _keep(entry)]
a.datas = [entry for entry in a.datas if _keep(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Uninstall",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    uac_admin=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(root / "assets" / "das_keyboard.ico")],
    version=str(root / "installer" / "uninstaller_version_info.txt"),
)
