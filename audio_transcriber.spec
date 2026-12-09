# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for AudioTranscriber (one-folder build).

Build on Windows:
    pip install -r requirements.txt pyinstaller
    pyinstaller --noconfirm audio_transcriber.spec

Result: dist/AudioTranscriber/AudioTranscriber.exe  (distribute the whole folder)
"""
from PyInstaller.utils.hooks import collect_all

hiddenimports = [
    "faster_whisper", "docx", "numpy", "tokenizers", "huggingface_hub",
    "ctranslate2", "onnxruntime", "av",
]
datas, binaries = [], []

# These packages ship native libraries / data files that PyInstaller's
# dependency analysis can miss - collect everything they ship.
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "av",
            "tokenizers", "numpy", "huggingface_hub"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass  # package not installed; skip

a = Analysis(
    ["audio_transcriber.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["torch", "matplotlib", "PyQt5", "PySide2", "PySide6", "IPython"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AudioTranscriber",
    debug=False,
    strip=False,
    upx=False,
    console=False,  # <- set True temporarily to see tracebacks while debugging
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="AudioTranscriber",
)
