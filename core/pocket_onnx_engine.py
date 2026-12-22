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
