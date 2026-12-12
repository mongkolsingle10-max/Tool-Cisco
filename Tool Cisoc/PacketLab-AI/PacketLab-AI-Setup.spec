# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['c:/Users/mongk/Desktop/Tool Cisoc/PacketLab-AI/installer/setup_wizard.py'],
    pathex=[],
    binaries=[],
    datas=[('c:/Users/mongk/Desktop/Tool Cisoc/PacketLab-AI/dist/PacketLab-AI-Portable.zip', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PacketLab-AI-Setup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
