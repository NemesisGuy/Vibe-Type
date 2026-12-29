# core/neutts_onnx_engine.py
"""In-process NeuTTS Mini 1 via ONNX Runtime (preferred when graphs exist).

Same contract as core/neutts_engine (native GGUF): voices are builtin names
(amelia/oscar/...) or custom stems in models/neutts_voices/ (.mtv + .json
sidecar with transcript/language). The ONNX bundle lives in
models/neutts_onnx/ (backbone/flow/event/decoder/encoder graphs + SPM model
+ frames.npz + runtime.json), exported by the neutts-port fork's
onnx_port exporters from the gated GGUFs. Falls back to the native engine
in core/tts.py when the bundle is absent.

Cloning in ONNX mode: encoder graph (PCM -> y) + attention-timing alignment
is NOT yet ported — cloned voices created natively (.mtv) play back fine;
creating new clones via ONNX is a follow-up (voice_make timing port).
"""
import logging
import os
import threading

import numpy as np

from core.neutts_engine import (
    BUILTIN_SPEAKERS, delete_voice as _native_delete_voice,
    list_custom_voices, neutts_voices_dir, normalize_neutts_voice_name,
)
from core.utils import get_resource_path

logger = logging.getLogger(__name__)

_runtime = None
_runtime_lock = threading.Lock()
_synth_lock = threading.Lock()


def neutts_onnx_bundle_dir():
    return get_resource_path(os.path.join("models", "neutts_onnx"))


def neutts_onnx_available():
    d = neutts_onnx_bundle_dir()
    needed = ("event_head.onnx", "minitts_spm.model", "frames.npz")
    import glob
    if not all(os.path.exists(os.path.join(d, f)) for f in needed):
        return False
    # flow/decoder may exist only as _int8 variants.
    for stem in ("flow_head", "minidec_batch"):
        if not glob.glob(os.path.join(d, f"{stem}*.onnx")):
            return False
    return bool(glob.glob(os.path.join(d, "backbone_step*.onnx")))


def _get_runtime():
    global _runtime
    with _runtime_lock:
        if _runtime is None:
            from core.neutts_onnx_runtime import NeuTTSOnnxRuntime
            _runtime = NeuTTSOnnxRuntime(neutts_onnx_bundle_dir())
        return _runtime


def _load_voice_spec(voice):
    """Resolve voice to (y_latents, stream, voice_units)."""
    from core.neutts_onnx_runtime import load_mtv
    from core.neutts_engine import _load_voice_meta
    name = (voice or "amelia").strip()
    if name in BUILTIN_SPEAKERS:
        import importlib.resources
        pkg = str(importlib.resources.files("neutts"))
        mtv = os.path.join(pkg, "voices", f"{name}.mtv")
        meta = {}
        vj = os.path.join(pkg, "voices", "voices.json")
        if os.path.exists(vj):
            import json
            meta = json.loads(open(vj, encoding="utf-8").read()).get(name, {})
        y, stream = load_mtv(mtv)
        transcript = meta.get("transcript", "")
    else:
        mtv = os.path.join(neutts_voices_dir(), name + ".mtv")
        if not os.path.exists(mtv):
            raise FileNotFoundError(f"NeuTTS voice '{name}' not found (.mtv missing).")
        y, stream = load_mtv(mtv)
        transcript = _load_voice_meta(name).get("transcript", "")
    units = transcript.split() if transcript else []
    return y, stream, units


def synthesize_voice(text_units, voice, seed=0, language="en"):
    """Synthesize units with a voice. Returns (samples_f32, 24000).

    Text is split at sentence level by the caller (tts layer); the decoder
    graph is fixed-frame so overlong inputs raise ValueError upstream.
    """
    runtime = _get_runtime()
    y, stream, voice_units = _load_voice_spec(voice)
    hp = runtime.hp
    li = hp["languages"].index(language) if language in hp["languages"] else 0
    prefix = [hp["lang0"] + li, hp["timestamps"]]
    text_all = _text_ids(runtime, voice_units + list(text_units))
    n_target = sum(1 for u in text_units if not _is_nonspeech(u))
    frames_x = runtime.generate_with_ids(
        prefix, text_all, y, stream, n_target, seed=int(seed))
    samples = runtime.decode(frames_x)
    return samples, 24000


def _is_nonspeech(unit):
    return not any(ch.isalpha() or ch.isdigit() for ch in unit)


def _text_ids(runtime, units):
    speech = [i for i, u in enumerate(units) if not _is_nonspeech(u)]
    if not speech:
        return []
    speech[0] = 0
    heads = set(speech)
    out = []
    for i, u in enumerate(units):
        if i in heads:
            out.append(runtime.hp["text_unit"])
        out.extend(1 + p for p in runtime.spm.encode(u))
    return out
