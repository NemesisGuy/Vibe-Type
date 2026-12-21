# core/model_downloads.py
"""First-run model downloads (release-plan item: no manual file placement).

Downloads stream to a `<dest>.part` file and are atomically moved into
place, so an interrupted download never leaves a corrupt model behind.
Progress is reported via callback(done_bytes, total_bytes).
"""
import os
import shutil
import urllib.request
import zipfile

from core.utils import get_resource_path

WHISPER_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-{name}.bin"
SILERO_URL = "https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v5.1.2.bin"
PARAKEET_URL = "https://huggingface.co/sakasegawa/parakeet-tdt-0.6b-v3-GGUF/resolve/main/parakeet-tdt-0.6B-v3-Q8_0.gguf"
PARAKEET_FILENAME = "parakeet-tdt-0.6B-v3-Q8_0.gguf"
REUSE_URL = "https://huggingface.co/sakasegawa/NVIDIA-NemotronLabs-RE-USE-GGUF/resolve/main/NVIDIA-NemotronLabs-RE-USE-10M-F32.gguf"
REUSE_FILENAME = "NVIDIA-NemotronLabs-RE-USE-10M-F32.gguf"
SPEECH_CPP_ZIP_URL = "https://github.com/nyosegawa/speech.cpp/releases/download/v0.20.0/speech-0.20.0-windows-x64-vulkan.zip"


def download_file(url, dest_path, progress_cb=None, chunk_size=1024 * 256):
    """Download `url` to `dest_path` atomically. Returns dest_path."""
    dest_path = os.path.abspath(dest_path)
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    tmp_path = dest_path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "VibeType/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(chunk_size)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if progress_cb:
                progress_cb(done, total)
    os.replace(tmp_path, dest_path)
    return dest_path


def whisper_model_url(name):
    return WHISPER_URL.format(name=name)


def download_whisper_model(name, progress_cb=None):
    dest = get_resource_path(os.path.join("models", "whisper", f"ggml-{name}.bin"))
    return download_file(whisper_model_url(name), dest, progress_cb)


def download_silero_vad(progress_cb=None):
    dest = get_resource_path(os.path.join("models", "whisper", "ggml-silero-v5.1.2.bin"))
    return download_file(SILERO_URL, dest, progress_cb)


def download_parakeet(progress_cb=None):
    dest = get_resource_path(os.path.join("models", "asr", PARAKEET_FILENAME))
    return download_file(PARAKEET_URL, dest, progress_cb)


def download_reuse(progress_cb=None):
    dest = get_resource_path(os.path.join("models", "enhance", REUSE_FILENAME))
    return download_file(REUSE_URL, dest, progress_cb)


POCKET_ONNX_FILES = [
    "bundle.json", "tokenizer.model", "bos_before_voice.npy",
    "flow_lm_main_int8.onnx", "flow_lm_flow_int8.onnx", "mimi_decoder_int8.onnx",
    "mimi_encoder.onnx", "text_conditioner.onnx",
]
POCKET_ONNX_BASE = "https://huggingface.co/KevinAHM/pocket-tts-onnx/resolve/main/onnx/english_2026-04/"
POCKET_BUILTIN_VOICES = ["alba", "marius", "javert", "jean", "fantine", "cosette", "eponine", "azelma"]


def download_pocket_onnx_bundle(progress_cb=None, hf_token=""):
    """Download the INT8 English ONNX bundle + builtin voice embeddings.

    Embeddings come from the gated kyutai/pocket-tts repo; with no token
    they are skipped (clone-by-WAV still works, builtin voices then need
    the hub fallback at runtime).
    """
    dest_dir = get_resource_path(os.path.join("models", "pocket_onnx", "english_2026-04"))
    os.makedirs(os.path.join(dest_dir, "embeddings"), exist_ok=True)
    for filename in POCKET_ONNX_FILES:
        dest = os.path.join(dest_dir, filename)
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            continue
        download_file(POCKET_ONNX_BASE + filename, dest, progress_cb)
    for voice in POCKET_BUILTIN_VOICES:
        dest = os.path.join(dest_dir, "embeddings", f"{voice}.safetensors")
        if os.path.exists(dest):
            continue
        url = ("https://huggingface.co/kyutai/pocket-tts/resolve/main/"
               f"languages/english_2026-04/embeddings/{voice}.safetensors")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "VibeType/1.0"})
            if hf_token:
                req.add_header("Authorization", f"Bearer {hf_token}")
            tmp = dest + ".part"
            with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
            os.replace(tmp, dest)
        except Exception:
            if os.path.exists(dest + ".part"):
                os.remove(dest + ".part")
    return dest_dir


def download_speech_cpp(progress_cb=None):
    """Download speech.cpp Windows zip and extract runtime files into bin/speech_cpp/."""
    bin_dir = get_resource_path(os.path.join("bin", "speech_cpp"))
    os.makedirs(bin_dir, exist_ok=True)
    zip_path = os.path.join(bin_dir, "_speech_download.zip")
    download_file(SPEECH_CPP_ZIP_URL, zip_path, progress_cb)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            members = [m for m in zf.namelist()
                       if m.endswith(".exe") or m.endswith(".dll")]
            for member in members:
                dest = os.path.join(bin_dir, os.path.basename(member))
                with zf.open(member) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
    finally:
        if os.path.exists(zip_path):
            os.remove(zip_path)
    exe = os.path.join(bin_dir, "speech.exe")
    if not os.path.exists(exe):
        raise RuntimeError("speech.cpp download did not produce speech.exe")
    return exe
