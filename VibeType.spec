# VibeType.spec
#
# To build the application, run the following command in the project root:
# pyinstaller VibeType.spec
#
# One-folder build (EXE exclude_binaries + COLLECT). Runtime data mirrors the
# dev layout that core.utils.get_resource_path expects:
#   bin/whisper_new/   whisper-cli.exe + DLLs
#   bin/speech_cpp/    speech.exe + ggml DLLs (RE-USE enhancement)
#   models/whisper/    ggml-*.bin
#   models/enhance/    NemotronLabs RE-USE GGUF
#   models/kokoro/     Kokoro ONNX models/voices
#   models/piper/      Piper voices (large; trim voices before a release build)
# NOTE: ZipVoice runs in a separate .venv_zipvoice interpreter and is NOT
# bundled by PyInstaller; packaged builds still need that venv beside the app
# (or ZipVoice disabled). Model trees total several GB — consider shipping
# without models/piper extras and using the in-app model download triggers.

import os
from PyInstaller.utils.hooks import collect_data_files

def _datas_if_exists(src, dst):
    return [(src, dst)] if os.path.exists(src) else []

datas = []
datas += _datas_if_exists('bin/whisper_new', 'bin/whisper_new')
datas += _datas_if_exists('bin/speech_cpp', 'bin/speech_cpp')
# Whisper models: keep-set only (tiny/base/small/medium + Silero VAD).
# The ~1 GB large model and *-q5_* duplicates on disk are dev-only downloads.
for _whisper_file in ('ggml-tiny.bin', 'ggml-base.bin', 'ggml-small.bin',
                      'ggml-medium.bin', 'ggml-silero-v5.1.2.bin'):
    datas += _datas_if_exists(f'models/whisper/{_whisper_file}', 'models/whisper')
datas += _datas_if_exists('models/enhance', 'models/enhance')
datas += _datas_if_exists('models/kokoro', 'models/kokoro')
datas += _datas_if_exists('models/asr', 'models/asr')
datas += _datas_if_exists('models/pocket_onnx', 'models/pocket_onnx')
# Piper voices: bundle only the configured/default voices, not all ~45
# voice packs (~3.3 GB). Add more models/piper/<voice>.onnx files here as needed.
# NOTE: only the two standard open Piper voices below are packaged. Local
# character/cloned voice models (e.g. vasco.onnx) must NOT be distributed.
for _piper_file in ('en_US-lessac-medium.onnx', 'en_US-lessac-medium.onnx.json',
                    'en_US-ryan-medium.onnx', 'en_US-ryan-medium.onnx.json'):
    datas += _datas_if_exists(f'models/piper/{_piper_file}', 'models/piper')
datas += _datas_if_exists('zipvoice_tts/samples', 'zipvoice_tts/samples')
datas += _datas_if_exists('assets', 'assets')
datas += _datas_if_exists('THIRD_PARTY_NOTICES.md', '.')
# Pocket worker runs as a loose script in its own venv, so it must ship as a file.
datas += _datas_if_exists('core/pocket_worker.py', 'core')
# Package data files the frozen imports need at runtime (kokoro_onnx reads
# config.json from its package dir at import/init time).
for _pkg in ('kokoro_onnx', 'misaki', 'language_tags', 'espeakng_loader'):
    try:
        datas += collect_data_files(_pkg)
    except Exception:
        pass

# --- Analysis Phase ---
a = Analysis(
    ['VibeType.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'pynput.keyboard._win32',
        'pynput.mouse._win32',
        'sounddevice',
        '_cffi_backend',
        'kokoro_tts.kokoro_tts',
        'kokoro_onnx',
        'kokoro_onnx.config',
        'sentencepiece',
        'misaki',
        'piper_tts.piper_tts',
        'uvicorn',
        'mcp',
        'win32com.client',
        'pythoncom',
        'pyaudio',
        'simpleaudio',
        'soundfile',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

# --- PYZ (Python Zipped Archive) Phase ---
pyz = PYZ(a.pure, a.zipped_data, cipher=None)

# --- EXE Phase (one-folder: binaries/datas go to COLLECT) ---
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='VibeType',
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
)

# --- COLLECT Phase (one-folder bundle) ---
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='VibeType',
)
