# core/neutts_engine.py
"""NeuTTS Mini 1 engine wrapper (Neuphonic, GGUF + native CPU runtime).

There is no published ONNX for NeuTTS Mini 1 (unlike Pocket TTS's KevinAHM
bundle) and building one ourselves is not practical: the 37M-param backbone
is llama.cpp-style GGUF with a custom streaming runtime, not a plain
transformer graph we could trace to ONNX. The good news is the official
`neutts` PyPI wheel ships a native C++ engine (neutts.dll, ~10 MB) that runs
pure CPU with no torch — 47 ms time-to-first-audio and ~0.1 RTF on phones,
206 MB peak RAM. It is loaded here via ctypes, exactly like the upstream
neutts_mini.py does, but against our own model folder so the gated download
is explicit and user-controlled (models/neutts/).

Licence: NeuTTS Open License 1.1 (free research / limited commercial below
$1M revenue; redistribution requires the licence text + change notices).
The voice encoder is Apache-2.0; builtin voices derive from FLEURS (CC-BY-4.0)
and Common Voice (CC0). See THIRD_PARTY_NOTICES.md.
"""
import logging
import os
import re
import threading
import time

import numpy as np

from core.utils import get_resource_path

logger = logging.getLogger(__name__)

REPO_ID = "neuphonic/neutts-mini-1"
BACKBONE_FILE = "neutts-backbone-q8_0.gguf"
DECODER_FILE = "neutts-decoder-q8_0.gguf"
ENCODER_FILE = "neutts-voice-encoder-q8_0.gguf"

# Mini 1 builtin speakers (neutts/voices/voices.json upstream).
BUILTIN_SPEAKERS = (
    "amelia", "oscar",                      # en
    "jonas", "lena", "felix",               # de
    "lucia", "carmen", "diego",             # es
    "camille", "chloe", "louis",            # fr
    "giulia", "marco",                      # it
    "haruka", "kenji",                      # ja
    "minji", "junho",                       # ko
    "rafael", "beatriz",                    # pt
    "wei", "mei", "hao",                    # zh
)

_model = None
_model_lock = threading.Lock()
_synth_lock = threading.Lock()
_lib = None
_data_dir = None
_lib_lock = threading.Lock()

# neutts_status -> exception class (mirrors upstream _runtime._ERRORS).
_STATUS_EXCEPTIONS = {1: ValueError, 2: FileNotFoundError, 5: ValueError, 6: MemoryError}


def neutts_models_dir():
    return get_resource_path(os.path.join("models", "neutts"))


def neutts_voices_dir():
    return get_resource_path(os.path.join("models", "neutts_voices"))


def neutts_models_ready():
    """True when backbone + decoder GGUFs are present locally."""
    d = neutts_models_dir()
    return (
        os.path.exists(os.path.join(d, BACKBONE_FILE))
        and os.path.exists(os.path.join(d, DECODER_FILE))
    )


def neutts_engine_ready():
    """True when the native neutts engine (neutts.dll / libneutts) is importable."""
    try:
        _load_lib()
        return True
    except Exception:
        return False


def _load_lib():
    """Load neutts.dll via ctypes (idempotent, thread-safe)."""
    global _lib, _data_dir
    if _lib is not None:
        return _lib
    with _lib_lock:
        if _lib is not None:
            return _lib
        import ctypes as C
        import importlib.resources

        # Prefer the pip-installed neutts wheel's bundled engine + data dir.
        try:
            pkg_dir = str(importlib.resources.files("neutts"))
        except Exception as exc:
            raise RuntimeError(
                "NeuTTS engine not installed. Run: pip install \"neutts>=2\" "
                "(ships neutts.dll + neutts-data; no torch needed)."
            ) from exc
        dll_name = "neutts.dll" if os.name == "nt" else "libneutts.so"
        dll_path = os.path.join(pkg_dir, dll_name)
        if not os.path.exists(dll_path):
            # Source/editable layouts put the build under site-packages/neutts/.
            import site
            for base in site.getsitepackages():
                candidate = os.path.join(base, "neutts", dll_name)
                if os.path.exists(candidate):
                    dll_path = candidate
                    break
        if not os.path.exists(dll_path):
            raise RuntimeError(
                f"NeuTTS native engine not found ({dll_path}). Reinstall the wheel: "
                "pip install \"neutts>=2\""
            )
        lib = C.CDLL(dll_path)

        class Options(C.Structure):
            _fields_ = [
                ("n_threads", C.c_int),
                ("data_dir", C.c_char_p),
                ("neural_engine", C.c_int),
                ("telemetry", C.c_int),
                ("reserved", C.c_int * 4),
            ]

        _AUDIO_CB = C.CFUNCTYPE(C.c_int, C.POINTER(C.c_float), C.c_size_t, C.c_void_p)
        _WORD_CB = C.CFUNCTYPE(None, C.c_int, C.c_char_p, C.c_double, C.c_double, C.c_void_p)
        _PTR = C.c_void_p
        _STR = C.c_char_p
        _OUT = C.POINTER(C.c_void_p)
        functions = {
            "neutts_last_error": (_STR, []),
            "neutts_options_default": (Options, []),
            "neutts_model_open": (C.c_int, [_STR, _STR, C.POINTER(Options), _OUT]),
            "neutts_model_close": (None, [_PTR]),
            "neutts_supports_language": (C.c_int, [_PTR, _STR]),
            "neutts_voice_open": (C.c_int, [_PTR, _STR, _STR, _STR, _OUT]),
            "neutts_voice_open_ex": (
                C.c_int, [_PTR, _STR, _STR, _STR, _OUT, C.POINTER(C.c_uint32)],
            ),
            "neutts_voice_create_ex": (
                C.c_int,
                [_PTR, _STR, C.POINTER(C.c_float), C.c_size_t, C.c_int, _STR, _STR, _STR]
                + [C.POINTER(C.c_uint32)],
            ),
            "neutts_voice_close": (None, [_PTR]),
            "neutts_synthesize": (C.c_int, [_PTR, _PTR, _STR, _STR, C.c_uint64, _OUT]),
            "neutts_synthesize_stream": (
                C.c_int, [_PTR, _PTR, _STR, _STR, C.c_uint64, _AUDIO_CB, _PTR, _OUT],
            ),
            "neutts_audio_samples": (C.POINTER(C.c_float), [_PTR, C.POINTER(C.c_size_t)]),
            "neutts_audio_cut_short": (C.c_int, [_PTR]),
            "neutts_audio_free": (None, [_PTR]),
        }
        for name, (restype, argtypes) in functions.items():
            fn = getattr(lib, name)
            fn.restype = restype
            fn.argtypes = argtypes
        lib._Options = Options
        lib._AUDIO_CB = _AUDIO_CB
        _lib = lib
        _data_dir = os.path.join(pkg_dir, "neutts-data")
        return _lib


def _check(lib, status):
    if status:
        import ctypes as C
        message = lib.neutts_last_error()
        text = message.decode("utf-8", "replace") if message else f"neutts status {status}"
        raise _STATUS_EXCEPTIONS.get(status, RuntimeError)(text)


def _resolve_hf_token(hf_token=""):
    """Config token first; fall back to the cached `hf auth login` token.

    The config-stored token can go stale (rotated/expired on HF) while the
    machine login still works — this keeps gated downloads working from the
    Settings tab without forcing a re-paste.
    """
    token = (hf_token or "").strip()
    if token:
        return token
    try:
        from huggingface_hub import get_token
        return get_token() or ""
    except Exception:
        return ""


def _get_model(hf_token=""):
    """Open the model once (singleton). Raises with a clear gated-download hint."""
    global _model
    with _model_lock:
        if _model is not None:
            return _model
        hf_token = _resolve_hf_token(hf_token)
        lib = _load_lib()
        if not neutts_models_ready():
            raise FileNotFoundError(
                "NeuTTS Mini 1 model files not downloaded yet "
                f"({neutts_models_dir()}). Accept the licence at "
                f"https://huggingface.co/{REPO_ID} with your account, then use "
                "'Download NeuTTS Mini 1' in Settings > NeuTTS."
                + (" (401 = terms not yet accepted for this repo.)" if _probe_gated(hf_token) else "")
            )
        import ctypes as C
        options = lib.neutts_options_default()
        options.n_threads = 0  # engine picks a good number
        options.data_dir = os.fsencode(_data_dir)
        options.neural_engine = 2  # off: CPU path only (no CoreML download on Windows anyway)
        options.telemetry = 0
        backbone = os.path.join(neutts_models_dir(), BACKBONE_FILE)
        decoder = os.path.join(neutts_models_dir(), DECODER_FILE)
        model = C.c_void_p()
        t0 = time.perf_counter()
        _check(lib, lib.neutts_model_open(
            os.fsencode(backbone), os.fsencode(decoder), C.byref(options), C.byref(model)
        ))
        _model = model
        logger.info(f"NeuTTS Mini 1 model loaded in {time.perf_counter() - t0:.2f}s")
        return _model


def _probe_gated(hf_token=""):
    """Best-effort: True if the gated repo still 401s with this token."""
    try:
        import urllib.request
        req = urllib.request.Request(
            f"https://huggingface.co/{REPO_ID}/resolve/main/config.json",
        )
        if hf_token:
            req.add_header("Authorization", f"Bearer {hf_token}")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status != 200
    except Exception:
        return True


def _c_text(text):
    if "\0" in (text or ""):
        raise ValueError("text contains a NUL character")
    return (text or "").encode("utf-8")


def _open_builtin_voice(lib, model, speaker):
    """Open a builtin .mtv voice shipped in the neutts wheel (amelia.mtv etc.)."""
    import ctypes as C
    import importlib.resources
    import json as _json

    pkg_dir = str(importlib.resources.files("neutts"))
    voices_json = os.path.join(pkg_dir, "voices", "voices.json")
    info = {}
    if os.path.exists(voices_json):
        try:
            info = _json.loads(open(voices_json, encoding="utf-8").read()).get(speaker, {})
        except Exception:
            info = {}
    mtv = os.path.join(pkg_dir, "voices", f"{speaker}.mtv")
    if not os.path.exists(mtv):
        raise FileNotFoundError(f"Builtin voice file missing: {mtv}")
    voice = C.c_void_p()
    _check(lib, lib.neutts_voice_open(
        model,
        os.fsencode(mtv),
        _c_text(info.get("transcript", "")),
        _c_text(info.get("language", "en")),
        C.byref(voice),
    ))
    return voice


def _resolve_voice(lib, model, voice):
    """Resolve a voice specifier to (voice_handle, owned_bool).

    Builtin names (amelia/oscar/...) open the wheel's .mtv. Custom names look
    for models/neutts_voices/<name>.mtv first, then <name>.wav (cloned on the
    fly needs a transcript — see create_voice_embedding; a bare .wav without
    transcript falls back to alba with a warning). Returns a fresh handle the
    caller must close.
    """
    name = (voice or "amelia").strip()
    if name in BUILTIN_SPEAKERS:
        return _open_builtin_voice(lib, model, name), True
    mtv = os.path.join(neutts_voices_dir(), name + ".mtv")
    if os.path.exists(mtv):
        import ctypes as C
        meta = _load_voice_meta(name)
        handle = C.c_void_p()
        _check(lib, lib.neutts_voice_open_ex(
            model, os.fsencode(mtv), _c_text(meta.get("transcript", "")),
            _c_text(meta.get("language", "en")), C.byref(handle), C.byref(C.c_uint32()),
        ))
        return handle, True
    wav = os.path.join(neutts_voices_dir(), name + ".wav")
    if os.path.exists(wav):
        meta = _load_voice_meta(name)
        if meta.get("transcript"):
            dest = create_voice_embedding(wav, name, hf_token=meta.get("hf_token", ""),
                                          transcript=meta["transcript"],
                                          language=meta.get("language", "en"))
            return _resolve_voice(lib, model, name)
        logger.warning("NeuTTS voice '%s' has a .wav but no transcript; "
                       "cloning requires the exact words. Falling back to amelia.", name)
    logger.warning("Unknown NeuTTS voice '%s'; falling back to amelia.", name)
    return _open_builtin_voice(lib, model, "amelia"), True


def _voice_meta_path(name):
    return os.path.join(neutts_voices_dir(), name + ".json")


def _load_voice_meta(name):
    path = _voice_meta_path(name)
    if os.path.exists(path):
        try:
            import json
            return json.loads(open(path, encoding="utf-8").read())
        except Exception:
            pass
    return {}


def _save_voice_meta(name, meta):
    os.makedirs(neutts_voices_dir(), exist_ok=True)
    import json
    tmp = _voice_meta_path(name) + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    os.replace(tmp, _voice_meta_path(name))


def normalize_neutts_voice_name(name):
    normalized = re.sub(r"[^a-z0-9_-]+", "-", (name or "").strip().lower())
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    if not normalized:
        raise ValueError("voice name must contain letters or numbers")
    if normalized in BUILTIN_SPEAKERS:
        raise ValueError(f"'{normalized}' is a builtin NeuTTS speaker; pick another name")
    return normalized


def list_custom_voices():
    """Custom cloned voice stems (.mtv/.wav) in models/neutts_voices/."""
    names = []
    try:
        for fn in sorted(os.listdir(neutts_voices_dir())):
            if fn.endswith((".mtv", ".wav")):
                names.append(os.path.splitext(fn)[0])
    except OSError:
        pass
    return names


def synthesize(text, voice="amelia", hf_token="", language="en", seed=0):
    """Batch-synthesize text. Returns (float32 samples, 24000)."""
    import ctypes as C
    lib = _load_lib()
    model = _get_model(hf_token)
    handle, owned = _resolve_voice(lib, model, voice)
    try:
        with _synth_lock:
            audio = C.c_void_p()
            _check(lib, lib.neutts_synthesize(
                model, handle, _c_text(text), _c_text(language), C.c_uint64(seed or 0),
                C.byref(audio),
            ))
            try:
                ptr = C.POINTER(C.c_float)()
                n = C.c_size_t()
                ptr = lib.neutts_audio_samples(audio, C.byref(n))
                samples = np.ctypeslib.as_array(ptr, (n.value,)).copy() if n.value else np.zeros(0, dtype=np.float32)
                return np.asarray(samples, dtype=np.float32).reshape(-1), 24000
            finally:
                lib.neutts_audio_free(audio)
    finally:
        if owned:
            lib.neutts_voice_close(handle)


def synthesize_stream(text, voice="amelia", hf_token="", language="en", seed=0, on_chunk=None):
    """Stream-synthesize, invoking on_chunk(samples) per chunk (for interrupt checks).

    Yields (chunk_float32, 24000). The synth lock is held for the whole
    iteration, matching synthesize() serialization.
    """
    import ctypes as C
    lib = _load_lib()
    model = _get_model(hf_token)
    handle, owned = _resolve_voice(lib, model, voice)
    chunks = []
    stopped = {"v": False}

    def _on_audio(samples_ptr, count, _user):
        if on_chunk is not None and on_chunk():
            stopped["v"] = True
            return 0
        arr = np.ctypeslib.as_array(samples_ptr, (count,)).copy() if count else np.zeros(0, dtype=np.float32)
        chunks.append(np.asarray(arr, dtype=np.float32).reshape(-1))
        return 1

    callback = lib._AUDIO_CB(_on_audio)
    _synth_lock.acquire()
    try:
        audio = C.c_void_p()
        _check(lib, lib.neutts_synthesize_stream(
            model, handle, _c_text(text), _c_text(language), C.c_uint64(seed or 0),
            callback, None, C.byref(audio),
        ))
        for chunk in chunks:
            yield chunk, 24000
        if audio:
            lib.neutts_audio_free(audio)
    finally:
        _synth_lock.release()
        if owned:
            lib.neutts_voice_close(handle)


def create_voice_embedding(audio_path, voice_name, transcript, hf_token="",
                           language="en", overwrite=False):
    """Clone a voice from a recording (+ its exact transcript) into a .mtv file.

    NeuTTS requires the transcript (unlike Pocket). Saves
    models/neutts_voices/<name>.mtv and a sidecar <name>.json with the
    transcript/language so the voice can be reopened later. Returns .mtv path.
    """
    import ctypes as C
    source = os.path.abspath(audio_path or "")
    if not os.path.exists(source):
        raise FileNotFoundError(f"Audio sample not found: {source}")
    if not (transcript or "").strip():
        raise ValueError("A transcript of the recording is required to clone a NeuTTS voice.")
    normalized = normalize_neutts_voice_name(voice_name)
    os.makedirs(neutts_voices_dir(), exist_ok=True)
    dest = os.path.join(neutts_voices_dir(), normalized + ".mtv")
    if os.path.exists(dest) and not overwrite:
        raise FileExistsError(
            f"NeuTTS voice '{normalized}' already exists. Pass overwrite=True to replace."
        )
    encoder = os.path.join(neutts_models_dir(), ENCODER_FILE)
    if not os.path.exists(encoder):
        raise FileNotFoundError(
            f"Voice encoder missing ({encoder}). Download it (Settings > NeuTTS > "
            "Download cloning encoder) — needed only to create new voices."
        )
    lib = _load_lib()
    model = _get_model(hf_token)

    # Load mono float audio (wav via stdlib wave; other formats via soundfile).
    samples, sr = _load_audio_mono(source)
    found = C.c_uint32()
    tmp = dest + ".part"
    with _synth_lock:
        _check(lib, lib.neutts_voice_create_ex(
            model, os.fsencode(encoder),
            samples.ctypes.data_as(C.POINTER(C.c_float)), len(samples), int(sr),
            _c_text(transcript), _c_text(language), os.fsencode(tmp), C.byref(found),
        ))
    os.replace(tmp, dest)
    _save_voice_meta(normalized, {"transcript": transcript, "language": language})
    _warn_voice_flags(found.value)
    logger.info(f"Created NeuTTS voice '{normalized}' from {source} -> {dest}")
    return dest


_VOICE_WARNINGS = (
    (1, "Recording under 3s clones less closely; 5-8s works best."),
    (2, "Long recording slows every request; 5-8s is enough."),
    (4, "Sound just before/after the speech may have been trimmed oddly."),
    (8, "Some word timings for this voice may be off."),
    (16, "Transcript may not match the recording — check every word."),
    (32, "Recording is noisy; the voice will be too."),
    (64, "Recording has no sound above 4 kHz (phone-like); keep 16 kHz+."),
    (128, "Recording has a lot of echo; record closer to the mic."),
)


def _warn_voice_flags(flags):
    for bit, message in _VOICE_WARNINGS:
        if flags & bit:
            logger.warning(f"NeuTTS clone warning: {message}")


def _load_audio_mono(path):
    """Load an audio file as mono float32 (wav via stdlib; else soundfile)."""
    if path.lower().endswith(".wav"):
        import wave
        with wave.open(path, "rb") as wf:
            sr = wf.getframerate()
            ch = max(1, wf.getnchannels())
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        elif sw == 4:
            audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
        elif sw == 1:
            audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        elif sw == 3:
            triplets = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            ints = triplets[:, 0] | (triplets[:, 1] << 8) | (triplets[:, 2] << 16)
            ints = np.where(ints >= 1 << 23, ints - (1 << 24), ints)
            audio = ints.astype(np.float32) / 8388608.0
        else:
            raise ValueError(f"Unsupported WAV sample width: {sw} bytes")
        if ch > 1:
            audio = audio.reshape(-1, ch).mean(axis=1)
        return np.ascontiguousarray(audio.reshape(-1), dtype=np.float32), int(sr)
    import soundfile as sf
    audio, sr = sf.read(path, dtype="float32", always_2d=True)
    return np.ascontiguousarray(audio.mean(axis=1).reshape(-1), dtype=np.float32), int(sr)


def delete_voice(name):
    """Delete a custom NeuTTS voice (.mtv/.wav + sidecar). Builtins unaffected."""
    normalized = (name or "").strip().lower()
    if normalized in BUILTIN_SPEAKERS:
        raise ValueError(f"'{normalized}' is a builtin NeuTTS speaker and cannot be deleted.")
    voices_dir = neutts_voices_dir()
    removed = []
    for ext in (".mtv", ".wav", ".json"):
        path = os.path.join(voices_dir, normalized + ext)
        if os.path.exists(path):
            os.remove(path)
            removed.append(path)
    if not removed:
        raise FileNotFoundError(
            f"No custom NeuTTS voice '{normalized}' found in {voices_dir}."
        )
    logger.info(f"Deleted NeuTTS custom voice '{normalized}' ({', '.join(removed)})")
    return removed[0]


def download_neutts_models(progress_cb=None, hf_token="", include_encoder=False, revision=None):
    """Download Mini 1 GGUFs (+ optional voice encoder) into models/neutts/.

    progress_cb(done_bytes, total_bytes) is called per file chunk.
    Raises PermissionError with an accept-terms hint on gated 401/403.
    """
    import urllib.request
    import urllib.error

    hf_token = _resolve_hf_token(hf_token)
    rev = revision or "0d00c58515ae2063ef41a9781a64005a0bab6ed0"
    base = f"https://huggingface.co/{REPO_ID}/resolve/{rev}/"
    files = [BACKBONE_FILE, DECODER_FILE] + ([ENCODER_FILE] if include_encoder else [])
    dest_dir = neutts_models_dir()
    os.makedirs(dest_dir, exist_ok=True)
    total_hint = sum(60_000_000 for _ in files)
    done = 0
    for filename in files:
        dest = os.path.join(dest_dir, filename)
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            continue
        url = base + filename
        req = urllib.request.Request(url, headers={"User-Agent": "VibeType/1.0"})
        if hf_token:
            req.add_header("Authorization", f"Bearer {hf_token}")
        tmp = dest + ".part"
        try:
            with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if progress_cb:
                        progress_cb(done, total_hint)
        except urllib.error.HTTPError as exc:
            if os.path.exists(tmp):
                os.remove(tmp)
            if exc.code in (401, 403):
                raise PermissionError(
                    f"Hugging Face denied {filename} (HTTP {exc.code}). Accept the model's "
                    f"terms at https://huggingface.co/{REPO_ID} with the account that owns "
                    "this token, then try again."
                ) from exc
            raise
        os.replace(tmp, dest)
    return dest_dir
