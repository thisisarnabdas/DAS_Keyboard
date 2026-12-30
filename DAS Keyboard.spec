# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for DAS Keyboard (one-folder, windowed).

a = Analysis(
    ['main.py'],
    pathex=['vendor/ansi2unicode'],
    binaries=[],
    datas=[
        ('assets/das_bird.png', 'assets'),
        ('assets/das_keyboard.ico', 'assets'),
        ('assets/fonts', 'assets/fonts'),
        ('assets/layouts', 'assets/layouts'),
        ('vendor/ansi2unicode/ansi2unicode/fonts', 'ansi2unicode/fonts'),
        ('vendor/ansi2unicode/LICENSE', 'ansi2unicode'),
        ('vendor/tinyasr', 'vendor/tinyasr'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# PyInstaller collects several Qt add-on libraries because the full PySide6
# wheel is installed. DAS Keyboard only uses QtCore, QtGui and QtWidgets on the
# Windows platform plugin, so drop unused QML, Quick, PDF, OpenGL fallback,
# network/TLS, image plugin and translation payloads. PyMuPDF 2.x also ships
# layout models and development headers that the converter does not use.
_DROP_BIN_PREFIXES = (
    'pymupdf/layout/',
    'pymupdf/mupdf-devel/',
    'PySide6/Qt6OpenGL.dll',
    'PySide6/Qt6Pdf.dll',
    'PySide6/Qt6Qml.dll',
    'PySide6/Qt6QmlMeta.dll',
    'PySide6/Qt6QmlModels.dll',
    'PySide6/Qt6QmlWorkerScript.dll',
    'PySide6/Qt6Quick.dll',
    'PySide6/Qt6Svg.dll',
    'PySide6/Qt6VirtualKeyboard.dll',
    'PySide6/Qt6Network.dll',
    'PySide6/QtNetwork.pyd',
    'PySide6/Qt6OpenGLWidgets.dll',
    'PySide6/opengl32sw.dll',
    'PySide6/libcrypto-3.dll',
    'PySide6/libssl-3.dll',
    'PySide6/plugins/imageformats/',
    'PySide6/plugins/iconengines/',
    'PySide6/plugins/generic/',
    'PySide6/plugins/networkinformation/',
    'PySide6/plugins/platforminputcontexts/',
    'PySide6/plugins/tls/',
    'PySide6/plugins/platforms/qdirect2d.dll',
    'PySide6/plugins/platforms/qminimal.dll',
    'PySide6/plugins/platforms/qoffscreen.dll',
    'PySide6/translations/',
)


def _keep(entry):
    name = entry[0].replace('\\', '/')
    return not name.startswith(_DROP_BIN_PREFIXES)


a.binaries = [entry for entry in a.binaries if _keep(entry)]
a.datas = [entry for entry in a.datas if _keep(entry)]

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DAS Keyboard',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='version_info.txt',
    icon=['assets/das_keyboard.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='DAS Keyboard',
)
