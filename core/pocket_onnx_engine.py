# core/pocket_onnx_engine.py
"""In-process Pocket TTS via ONNX Runtime (KevinAHM pocket-tts-onnx bundle).

Preferred Pocket path: no separate venv, no torch upgrade, no HF token
needed for bundled voices (weights are public CC-BY-4.0 in the bundle;
builtin voice embeddings are loaded from the local bundle first).
Falls back to the .venv_pocket worker (core/pocket_engine.py) when the
ONNX bundle is absent.
"""
import os
import threading

import numpy as np

from core.utils import get_resource_path

_LANGUAGE = "english_2026-04"
_runtime = None
_runtime_lock = threading.Lock()
_synth_lock = threading.Lock()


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
        _runtime = PocketTTSOnnx(models_dir=models_root, language=_LANGUAGE,
                                 precision="int8", device="cpu")
        return _runtime


def synthesize_with_bundle(text, voice, hf_token=""):
    """Synthesize with the ONNX bundle. Returns (float32 samples, sample_rate)."""
    runtime = _get_runtime(hf_token)
    with _synth_lock:
        audio = runtime.generate(text, voice=voice)
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    return samples, int(runtime.sample_rate)
