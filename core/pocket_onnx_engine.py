# core/pocket_onnx_engine.py
"""In-process Pocket TTS via ONNX Runtime (KevinAHM pocket-tts-onnx bundle).

Preferred Pocket path: no separate venv, no torch upgrade, no HF token
needed for bundled voices (weights are public CC-BY-4.0 in the bundle;
builtin voice embeddings are loaded from the local bundle first).
Falls back to the .venv_pocket worker (core/pocket_engine.py) when the
ONNX bundle is absent.
"""
import logging
import os
import re
import threading
import time

import numpy as np

from core.utils import get_resource_path

logger = logging.getLogger(__name__)

_LANGUAGE = "english_2026-04"
_runtime = None
_runtime_lock = threading.Lock()
_synth_lock = threading.Lock()
_warm_thread = None


def bundle_dir():
    return get_resource_path(os.path.join("models", "pocket_onnx", _LANGUAGE))


def pocket_onnx_available():
    d = bundle_dir()
    return (
        os.path.exists(os.path.join(d, "bundle.json"))
        and os.path.exists(os.path.join(d, "tokenizer.model"))
        and (os.path.exists(os.path.join(d, "flow_lm_main_int8.onnx"))
             or os.path.exists(os.path.join(d, "flow_lm_main.onnx")))
    )


def _get_runtime(hf_token=""):
    global _runtime
    with _runtime_lock:
        if _runtime is not None:
            return _runtime
        if hf_token and not os.environ.get("HF_TOKEN"):
            os.environ["HF_TOKEN"] = hf_token
        from core.pocket_onnx_runtime import PocketTTSOnnx
        models_root = get_resource_path(os.path.join("models", "pocket_onnx"))
        _load_t0 = time.perf_counter()
        _runtime = PocketTTSOnnx(models_dir=models_root, language=_LANGUAGE,
                                 precision="int8", device="cpu")
        logger.info(f"Pocket ONNX runtime loaded in {time.perf_counter() - _load_t0:.2f}s")
        return _runtime


def prepare_pocket_onnx_async(hf_token=""):
    """Start loading the ONNX runtime in a daemon thread (app-start pre-warm).

    Moves the ~2-3 s first-use model load off the first utterance. Returns
    the warmup thread, or None if already loaded/warming. Failures are
    swallowed here; the real synthesis path will surface/retry the error.
    """
    global _warm_thread
    if _runtime is not None:
        return None
    if _warm_thread is not None and _warm_thread.is_alive():
        return _warm_thread

    def _load():
        try:
            _get_runtime(hf_token)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Pocket ONNX pre-warm failed (%s); will retry on first synth.", exc)

    _warm_thread = threading.Thread(target=_load, daemon=True, name="pocket-onnx-warmup")
    _warm_thread.start()
    return _warm_thread


def synthesize_with_bundle(text, voice, hf_token=""):
    """Synthesize with the ONNX bundle. Returns (float32 samples, sample_rate)."""
    runtime = _get_runtime(hf_token)
    with _synth_lock:
        audio = runtime.generate(text, voice=voice)
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    return samples, int(runtime.sample_rate)


def synthesize_stream(text, voice, hf_token=""):
    """Yield audio chunks as generated (first chunk in ~1-2 s vs full synth).

    Yields (chunk_float32, sample_rate) per chunk. The synth lock is held
    for the whole iteration, matching synthesize_with_bundle serialization.
    """
    runtime = _get_runtime(hf_token)
    _synth_lock.acquire()
    try:
        for chunk in runtime.stream(text, voice=voice):
            yield np.asarray(chunk, dtype=np.float32).reshape(-1), int(runtime.sample_rate)
    finally:
        _synth_lock.release()


def split_sentences(text):
    """Split text into sentences for progressive (grouped) synthesis."""
    parts = re.split(r"(?<=[.!?…])\s+|\n+", (text or "").strip())
    return [p.strip() for p in parts if p and p.strip()]


def synthesize_sentence_groups(text, voice, hf_token=""):
    """Yield batch-synthesized audio per progressive sentence group.

    Group sizes grow 1, 2, 3, 3, ... sentences: the first group (one
    sentence) finishes fast for low first-audio latency, later groups are
    larger for efficiency. Each group is synthesized with the batch
    generate() (gapless audio within the group); callers overlap playback
    of earlier groups with synthesis of later ones (producer thread), so
    no chunk-arrival underruns occur like the frame-stream pacing can cause.
    Yields (float32 samples, sample_rate) per group.
    """
    runtime = _get_runtime(hf_token)
    sentences = split_sentences(text)
    if not sentences:
        return
    idx = 0
    group_size = 1
    with _synth_lock:
        while idx < len(sentences):
            group = sentences[idx:idx + group_size]
            idx += len(group)
            audio = runtime.generate(" ".join(group), voice=voice)
            yield np.asarray(audio, dtype=np.float32).reshape(-1), int(runtime.sample_rate)
            group_size = min(group_size + 1, 3)


def pocket_voices_dir():
    """Directory for user-created cloned voices (scanned by the voice dropdown)."""
    return get_resource_path(os.path.join("models", "pocket_voices"))


def normalize_voice_name(name):
    """Voice stem from a display name: lowercase [a-z0-9_-], dashes collapsed.

    Mirrors PocketTTS-MCP's _normalize_voice_name so names port across projects.
    """
    normalized = re.sub(r"[^a-z0-9_-]+", "-", (name or "").strip().lower())
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    if not normalized:
        raise ValueError("voice name must contain letters or numbers")
    return normalized


def create_voice_embedding(audio_path, voice_name, hf_token="", overwrite=False):
    """Create a reusable Pocket voice embedding from an audio sample.

    Encodes the sample with the ONNX runtime, exports the conditioned state
    to safetensors in kyutai "module/key" format (same layout as the builtin
    alba.safetensors, so the existing loader reads it unchanged), and saves
    it as models/pocket_voices/<name>.safetensors. Returns the saved path.

    The new voice is immediately usable: _resolve_pocket_voice finds the
    .safetensors by stem, and the Settings dropdown lists it.
    """
    source = os.path.abspath(audio_path or "")
    if not os.path.exists(source):
        raise FileNotFoundError(f"Audio sample not found: {source}")
    normalized = normalize_voice_name(voice_name)
    dest_dir = pocket_voices_dir()
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, normalized + ".safetensors")
    if os.path.exists(dest) and not overwrite:
        raise FileExistsError(
            f"Voice embedding already exists: {normalized}. Pass overwrite=True to replace."
        )
    runtime = _get_runtime(hf_token)
    with _synth_lock:
        state = runtime.prepare_voice_state(source)
        flat = {}
        for entry in runtime.flow_state_manifest:
            tensor = state.get(entry["input_name"])
            if tensor is None:
                continue
            tensor = np.array(tensor, copy=True)
            if tensor.size == 0:
                # Zero-size placeholders (e.g. current_end) are re-derived by
                # the loader; skip them so safetensors round-trips cleanly.
                continue
            flat[f"{entry['module']}/{entry['key']}"] = np.ascontiguousarray(tensor)
    if not flat:
        raise RuntimeError("Embedding export produced no tensors (empty voice state).")
    from safetensors.numpy import save_file
    tmp = dest + ".part"
    save_file(flat, tmp, metadata={"format": "pt"})
    os.replace(tmp, dest)
    logger.info(f"Created Pocket voice embedding '{normalized}' from {source} -> {dest}")
    return dest


def delete_voice_embedding(name):
    """Delete a user-created voice (<name>.safetensors or .wav in pocket_voices).

    Builtin voices live in the ONNX bundle and cannot be deleted here.
    Returns the deleted file path. Raises FileNotFoundError if no custom
    voice with that stem exists.
    """
    normalized = normalize_voice_name(name)
    voices_dir = pocket_voices_dir()
    for ext in (".safetensors", ".wav"):
        candidate = os.path.join(voices_dir, normalized + ext)
        if os.path.exists(candidate):
            os.remove(candidate)
            logger.info(f"Deleted Pocket custom voice '{normalized}' ({candidate})")
            # Drop cached voice state so the deleted voice can't be reused
            # from memory under its stem/path keys.
            runtime = _runtime
            if runtime is not None:
                for cache in (getattr(runtime, "_voice_cache", None),
                              getattr(runtime, "_voice_state_cache", None)):
                    if isinstance(cache, dict):
                        for key in (normalized, candidate, os.path.abspath(candidate)):
                            cache.pop(key, None)
            return candidate
    raise FileNotFoundError(
        f"No custom Pocket voice '{normalized}' found in {voices_dir} "
        f"(builtin voices cannot be deleted)."
    )
