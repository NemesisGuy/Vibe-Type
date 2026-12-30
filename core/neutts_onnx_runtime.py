# core/neutts_onnx_runtime.py
"""NeuTTS Mini 1 ONNX runtime (graphs exported in neutts-port fork).

Deliberately vendored/minimal: ONNX sessions for
  backbone_step_cap<CAP>.onnx — 1-position step w/ KV state (prefill + gen)
  flow_head.onnx / event_head.onnx — per-step heads
  minidec_batch.onnx              — latents -> audio (batch decode)
  voice_encoder.onnx              — PCM -> y latents (cloning)
plus the generation driver: frontend units -> SPM ids (via the extracted
model) -> CFG-prefill (zc/zv) -> ref-gap tail -> grammar-masked Gumbel
step loop (MSVC-exact MT19937_64 replica) -> post frames -> decoder.

Licence: NeuTTS Open License 1.1 (converted weights are derivative works;
see THIRD_PARTY_NOTICES.md). Graphs are user-downloaded/exported locally
from the gated GGUFs — nothing gated is redistributed by VibeType itself.
"""
import logging
import math
import os
import struct
import threading

import numpy as np

logger = logging.getLogger(__name__)

# Event id space (minitts.h)
FRAME, EOS, START0, END0, DUR0, DUR_MAX = 0, 1, 2, 6, 10, 100
NE = DUR0 + DUR_MAX + 1  # 111
F_SEC, RES_SEC = 0.08, 0.02  # frame seconds / event resolution seconds
_STEPS = 4


# --------------------------------------------------------------- RNG replica

class _MT19937_64:
    """MSVC STL mt19937_64 replica (tempering t=37 differs from canonical)."""

    _NN, _MM = 312, 156
    _MATRIX_A = 0xB5026F5AA96619E9
    _UM = 0xFFFFFFFF80000000
    _LM = 0x7FFFFFFF
    _MASK = (1 << 64) - 1

    def __init__(self, seed):
        self.state = [0] * self._NN
        self.state[0] = seed & self._MASK
        for i in range(1, self._NN):
            prev = self.state[i - 1]
            self.state[i] = (6364136223846793005 * (prev ^ (prev >> 62)) + i) & self._MASK
        self.idx = self._NN

    def _twist(self):
        st = self.state
        for i in range(self._NN):
            x = (st[i] & self._UM) | (st[(i + 1) % self._NN] & self._LM)
            xA = x >> 1
            if x & 1:
                xA ^= self._MATRIX_A
            st[i] = st[(i + self._MM) % self._NN] ^ xA
        self.idx = 0

    def next(self):
        if self.idx >= self._NN:
            self._twist()
        y = self.state[self.idx]
        self.idx += 1
        y ^= (y >> 29) & 0x5555555555555555
        y ^= (y << 17) & 0x71D67FFFEDA60000
        y ^= (y << 37) & 0xFFF7EEE000000000  # MSVC tempering (not canonical t=14)
        y ^= y >> 43
        return y & self._MASK

    def unit(self):
        # C++: (float)g() / 2^64 with float32 rounding of the uint64 first.
        return float(np.float32(self.next()) / np.float32(18446744073709551616.0))


class _Draws:
    """Mirrors minitts::NativeDraws (g_ for eps, gc_ for q/refgap)."""

    def __init__(self, seed):
        self.g = _MT19937_64(seed & ((1 << 64) - 1))
        self.gc = _MT19937_64((seed ^ 0x9E3779B97F4A7C15) & ((1 << 64) - 1))

    def eps(self, n):
        out = np.zeros(n, dtype=np.float64)
        i = 0
        while i < n:
            while True:
                u = 2.0 * self.g.unit() - 1.0
                v = 2.0 * self.g.unit() - 1.0
                s = u * u + v * v
                if not (s > 1.0 or s == 0.0):
                    break
            f = math.sqrt(-2.0 * math.log(s) / s)
            out[i] = u * f
            if i + 1 < n:
                out[i + 1] = v * f
            i += 2
        return out

    def q(self, n):
        out = np.zeros(n, dtype=np.float64)
        for i in range(n):
            while True:
                v = -math.log(1.0 - self.gc.unit())
                if v > 0.0:
                    break
            out[i] = v
        return out


def _gumbel_argmax(logits, q, allowed=None):
    """Mirror of draw(): argmax of p_i / q_i over allowed (Gumbel-max)."""
    if allowed is None:
        allowed = [True] * len(logits)
    mx = -math.inf
    for i in range(len(logits)):
        if allowed[i] and logits[i] > mx:
            mx = float(logits[i])
    best, bv = -1, -1.0
    for i in range(len(logits)):
        if not allowed[i]:
            continue
        r = math.exp(float(logits[i]) - mx) / q[i]
        if best < 0 or r > bv:
            best, bv = i, r
    return best


# ------------------------------------------------------------------ grammar

class _Grammar:
    """Mirror of minitts Grammar state machine (phases + allowed masks)."""

    FREE, STRESS, OPEN, GAP, PAUSE, TRAIL = 0, 1, 2, 3, 4, 5

    def __init__(self, n_units, ref_timed, until=0.0):
        self.n_units = n_units
        self.done = 0
        self.phase = self.PAUSE if (ref_timed and n_units) else self.FREE
        self.last_end = 0.0
        self.start = 0.0
        self.end = 0.0
        self.until = until
        self.has_end = False

    @staticmethod
    def _time(frames, o):
        return frames * F_SEC + o * RES_SEC

    @staticmethod
    def _slot(t, frames):
        j0 = frames * F_SEC
        o = int(round((t - j0) / RES_SEC))
        return o, (0 <= o < _STEPS and abs(t - (j0 + o * RES_SEC)) < 1e-6)

    def allowed(self, frames):
        al = [0] * NE
        if self.phase == self.GAP:
            last = self.done == self.n_units
            o, _fits = self._slot(self.last_end, frames)
            e = int(round(self.last_end / RES_SEC))
            for g in range(1, DUR_MAX + 1):
                al[DUR0 + g] = 1 if (not last or (e + g) % _STEPS == 0) else 0
            if last:
                al[EOS] = 1 if o == 0 else 0
            elif 0 <= o < _STEPS:
                al[START0 + o] = 1
            return -1, al
        if self.phase in (self.PAUSE, self.TRAIL):
            o, fits = self._slot(self.until, frames)
            if fits:
                return (EOS if self.phase == self.TRAIL else START0 + o), al
            al[FRAME] = 1
            return -1, al
        if self.phase == self.STRESS:
            for g in range(1, DUR_MAX + 1):
                al[DUR0 + g] = 1
            return -1, al
        if self.phase == self.OPEN:
            if not self.has_end:
                al[FRAME] = 1
                for oo in range(_STEPS):
                    al[END0 + oo] = 1 if self._time(frames, oo) >= self.start + RES_SEC - 1e-6 else 0
                return -1, al
            o, fits = self._slot(self.end, frames)
            if fits:
                return END0 + o, al
            al[FRAME] = 1
            return -1, al
        al[FRAME] = 1
        if self.done < self.n_units:
            for oo in range(_STEPS):
                al[START0 + oo] = 1 if self._time(frames, oo) >= self.last_end - 1e-6 else 0
            return -1, al
        al[EOS] = 1
        return -1, al

    def advance(self, c, frames):
        if START0 <= c < END0:
            self.start = self._time(frames, c - START0)
            self.phase = self.STRESS
        elif self.phase == self.GAP and DUR0 <= c < NE:
            self.until = self.last_end + (c - DUR0) * RES_SEC
            self.phase = self.TRAIL if self.done == self.n_units else self.PAUSE
        elif DUR0 <= c < NE:
            self.end = self.start + (c - DUR0) * RES_SEC
            self.has_end = True
            self.phase = self.OPEN
        elif END0 <= c < DUR0:
            self.last_end = self.end if self.has_end else self._time(frames, c - END0)
            self.done += 1
            self.has_end = False
            self.phase = self.GAP


# ------------------------------------------------------------------- prompt

def _is_nonspeech(unit):
    return not any(ch.isalpha() or ch.isdigit() for ch in unit)


def text_ids(units, spm, hp):
    """Mirror of text_ids(): speech-head markers (4010) + spm(+1) per unit."""
    speech = [i for i, u in enumerate(units) if not _is_nonspeech(u)]
    if not speech:
        return []
    speech[0] = 0
    heads = set(speech)
    out = []
    for i, u in enumerate(units):
        if i in heads:
            out.append(hp["text_unit"])
        out.extend(1 + p for p in spm.encode(u))
    return out


def load_mtv(path):
    """Parse .mtv voice: returns (y [frames,512] float32, stream int32)."""
    with open(path, "rb") as f:
        magic = f.read(4)
        assert magic == b"MTV1", f"bad voice file {path}"
        frames, dim, slen = struct.unpack("<III", f.read(12))
        assert dim == 512
        y = np.frombuffer(f.read(4 * frames * dim), dtype=np.float32).reshape(frames, dim).copy()
        stream = np.frombuffer(f.read(4 * slen), dtype=np.int32).copy()
    return y, stream


# ------------------------------------------------------------------- runtime

class NeuTTSOnnxRuntime:
    """Session owner + generation driver for the ONNX NeuTTS bundle."""

    def __init__(self, bundle_dir, cap=None):
        import onnxruntime as ort

        self._ort = ort
        self.bundle_dir = bundle_dir
        self.cap = cap  # resolved from the step graph input shape below if None
        so = ort.SessionOptions()
        # Threads: measured best at 4 on this machine (batched GEMMs benefit);
        # env override wins. Capped at CPU count for smaller machines.
        _def_threads = str(min(4, os.cpu_count() or 2))
        so.intra_op_num_threads = int(os.environ.get("VIBETYPE_NEUTTS_THREADS", _def_threads))
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        # Windowed-attention experiment (onnx-windowed-attn branch):
        # VIBETYPE_NEUTTS_WINDOW=256 selects backbone_step_*_w256 graphs and
        # disables the (full-attention) dual graph. Default: full attention.
        self._window = os.environ.get("VIBETYPE_NEUTTS_WINDOW") or None
        self._sess = {}
        for name in ("backbone_step", "flow_head", "event_head",
                     "minidec_batch", "voice_encoder"):
            path = self._find(name)
            if name == "backbone_step" and self._window:
                wpath = self._find_windowed(self._window)
                if wpath is not None:
                    path = wpath
                else:
                    logger.warning(
                        "NeuTTS windowed step graph w%s not found; using full step.",
                        self._window)
            if path is None:
                raise FileNotFoundError(
                    f"NeuTTS ONNX graph '{name}' not found in {bundle_dir}. "
                    "Export it with the neutts-port onnx_port exporters."
                )
            self._sess[name] = ort.InferenceSession(
                path, sess_options=so, providers=["CPUExecutionProvider"])
        # Optional batch-prefill graph (falls back to per-position stepping).
        self._prefill = None
        self._prefill_seq = 0
        ppath = self._find("backbone_prefill")
        if ppath is not None:
            try:
                self._prefill = ort.InferenceSession(
                    ppath, sess_options=so, providers=["CPUExecutionProvider"])
                self._prefill_seq = int(self._prefill.get_inputs()[0].shape[0])
            except Exception as exc:
                logger.warning("NeuTTS prefill graph failed to load (%s); using step loop.", exc)
                self._prefill = None
        if self.cap is None:
            # k_cache shape [A, H, CAP, dh] — read CAP from the graph.
            shape = self._sess["backbone_step"].get_inputs()[5].shape
            self.cap = int(shape[2])
        # Optional dual-branch step graph (batched branches = batch dim 2;
        # one call replaces two backbone_step calls, fp32 bit-exact vs the
        # single graph). Falls back cleanly; VIBETYPE_NEUTTS_DUAL=0 disables.
        self._dual = None
        dpath = self._find("backbone_dualstep")
        if (dpath is not None and not self._window
                and os.environ.get("VIBETYPE_NEUTTS_DUAL", "1") != "0"):
            try:
                dual = ort.InferenceSession(
                    dpath, sess_options=so, providers=["CPUExecutionProvider"])
                kc_shape = dual.get_inputs()[5].shape  # kc [2, A, H, CAP, dh]
                if int(kc_shape[3]) == self.cap:
                    self._dual = dual
                else:
                    logger.warning(
                        "NeuTTS dual-step graph cap %s != step cap %s; ignoring dual graph.",
                        kc_shape[3], self.cap)
            except Exception as exc:
                logger.warning("NeuTTS dual-step graph failed to load (%s); using single-step.", exc)
                self._dual = None
        # tokenizer
        import sentencepiece as spm_mod
        spm_path = os.path.join(bundle_dir, "minitts_spm.model")
        if not os.path.exists(spm_path):
            raise FileNotFoundError(f"SPM model missing: {spm_path}")
        self.spm = spm_mod.SentencePieceProcessor(model_file=spm_path)
        self.hp = self._load_hp(bundle_dir)
        self._lock = threading.Lock()

    def _find(self, name):
        import glob
        import re
        # Prefer INT8-quantized variants (2-4x smaller/faster); fall back to fp32.
        # Windowed variants (*_w<N>.onnx) are experiment-only: excluded here,
        # selected explicitly via _find_windowed when VIBETYPE_NEUTTS_WINDOW set.
        win_re = re.compile(r"_w\d+(_int8)?\.onnx$")
        hits = sorted(glob.glob(os.path.join(self.bundle_dir, f"{name}*_int8.onnx")))
        hits = [h for h in hits if not win_re.search(os.path.basename(h))]
        if hits:
            return hits[0]
        hits = sorted(glob.glob(os.path.join(self.bundle_dir, f"{name}*.onnx")))
        hits = [h for h in hits if not win_re.search(os.path.basename(h))]
        return hits[0] if hits else None

    def _find_windowed(self, window):
        import glob
        hits = sorted(glob.glob(os.path.join(
            self.bundle_dir, f"backbone_step_cap*_w{window}_int8.onnx")))
        if hits:
            return hits[0]
        hits = sorted(glob.glob(os.path.join(
            self.bundle_dir, f"backbone_step_cap*_w{window}.onnx")))
        return hits[0] if hits else None

    def _load_hp(self, bundle_dir):
        import json
        path = os.path.join(bundle_dir, "runtime.json")
        if os.path.exists(path):
            return json.load(open(path, encoding="utf-8"))
        # Defaults from the Mini 1 GGUF (verified in port spike).
        return {
            "lang0": 4001, "text_unit": 4010, "timestamps": 4011, "ev0": 4012,
            "xdim": 96, "z_dim": 128, "d": 512, "heads": 8,
            "languages": ["en", "fr", "de", "es", "pt", "it", "ko", "zh", "ja"],
            "frames_scale": 1.148017, "steps": 4, "temp": 0.3,
            "text": 1.0, "voice": 0.3, "ref_gap": True, "dur_floor": 8,
            "event_temp": 1.0, "max_frames_cap": 375,
            "r50": [3.6, 2.45, 2.9, 2.82, 3.32, 2.83, 1.07, 2.26, 2.47],
            "schedule": [[0, -1], [1, -1], [2, -1], [3, -1], [4, -1], [5, -1],
                         [3, 0], [4, 0], [5, 0], [6, -1], [7, -1], [8, -1]],
            "apps": 12,
        }

    # -- frames <-> latents (frames.down_t/up_t graphs fused into runtime
    #    constants would be ideal; V1 keeps them as numpy matmuls loaded from
    #    the bundle's frames.npz if present, else identity-ish fallback).
    def _frames_tensors(self):
        if hasattr(self, "_fr"):
            return self._fr
        path = os.path.join(self.bundle_dir, "frames.npz")
        if os.path.exists(path):
            d = np.load(path)
            self._fr = (d["mean"].astype(np.float32),
                        d["down_t"].astype(np.float32),
                        d["up_t"].astype(np.float32))
        else:
            raise FileNotFoundError(
                f"frames.npz missing in {self.bundle_dir} (export frames tensors "
                "from the backbone GGUF: mean/down_t/up_t).")
        return self._fr

    def x_of_y(self, y):
        mean, down_t, _up = self._frames_tensors()
        return ((y - mean) @ down_t.T) / self.hp["frames_scale"]

    def y_of_x(self, x):
        mean, _down, up_t = self._frames_tensors()
        return mean + (x * self.hp["frames_scale"]) @ up_t.T

    def post(self, y):
        path = os.path.join(self.bundle_dir, "frames.npz")
        if not hasattr(self, "_post_ab"):
            if not os.path.exists(path):
                return y
            d = np.load(path)
            if "post_a" not in d:
                self._post_ab = None
            else:
                self._post_ab = (d["post_a"].astype(np.float64), d["post_b"].astype(np.float64))
        if self._post_ab is None:
            return y
        mean, down_t, up_t = self._frames_tensors()
        a, b = self._post_ab
        xs = (y.astype(np.float64) - mean) @ down_t.T.astype(np.float64)
        dx = a * xs + b - xs
        return (y.astype(np.float64) + dx @ up_t.T.astype(np.float64)).astype(np.float32)

    # ------------------------------------------------------------- stepping

    def _bind(self, binding, name, arr):
        """bind_input with this ORT build's explicit signature."""
        arr = np.ascontiguousarray(arr)
        binding.bind_input(name, "cpu", 0, arr.dtype, list(arr.shape), arr.ctypes.data)
        return arr  # keep ref alive via caller-held buffers

    def _bind_out(self, binding, name, arr):
        arr = np.ascontiguousarray(arr)
        binding.bind_output(name, "cpu", 0, arr.dtype, list(arr.shape), arr.ctypes.data)
        return arr

    def _step(self, state, tok, x, bos, is_frame, pos):
        sess = self._sess["backbone_step"]
        if state.get("io_binding") is not None:
            # Zero-copy path: KV input/output pointers target the SAME
            # persistent numpy buffers; ORT reads/writes in place.
            binding = state["io_binding"]
            scratch = state["scratch"]
            scratch["tok"] = np.array([tok], dtype=np.int64)
            scratch["x"] = np.asarray(x, dtype=np.float32)
            scratch["bos"] = np.array([bos], dtype=np.float32)
            scratch["is_frame"] = np.array([is_frame], dtype=np.float32)
            scratch["pos"] = np.array([pos], dtype=np.int64)
            self._bind(binding, "tok", scratch["tok"])
            self._bind(binding, "x", scratch["x"])
            self._bind(binding, "bos", scratch["bos"])
            self._bind(binding, "is_frame", scratch["is_frame"])
            self._bind(binding, "pos", scratch["pos"])
            self._bind(binding, "k_cache", state["k"])
            self._bind(binding, "v_cache", state["v"])
            self._bind_out(binding, "k_out", state["k"])
            self._bind_out(binding, "v_out", state["v"])
            self._bind_out(binding, "z", state["z_buf"])
            sess.run_with_iobinding(binding)
            return state["z_buf"].astype(np.float32)
        feeds = {
            "tok": np.array([tok], dtype=np.int64),
            "x": np.asarray(x, dtype=np.float32),
            "bos": np.array([bos], dtype=np.float32),
            "is_frame": np.array([is_frame], dtype=np.float32),
            "pos": np.array([pos], dtype=np.int64),
            "k_cache": state["k"],
            "v_cache": state["v"],
        }
        z, k_out, v_out = sess.run(None, feeds)
        state["k"], state["v"] = k_out, v_out
        return z.astype(np.float32)

    def _step_dual(self, state_c, state_v, tok, x, bos, is_frame, pos_c, pos_v):
        """One dual-branch step (both branches, one batched graph call).

        IO-binding is intentionally not used here: the win comes from
        halving calls and batched GEMMs, and plain feeds keep this path
        simple. Falls back to two _step calls when no dual graph is loaded
        (which also honours the IO-binding path via _step).
        """
        if self._dual is None:
            zc = self._step(state_c, tok, x, bos, is_frame, pos_c)
            zv = self._step(state_v, tok, x, bos, is_frame, pos_v)
            return zc, zv
        xx = np.zeros(self.hp["xdim"], dtype=np.float32) if x is None else np.asarray(x, dtype=np.float32)
        z, k_out, v_out = self._dual.run(None, {
            "tok": np.array([tok], dtype=np.int64),
            "x": xx,
            "bos": np.array([bos], dtype=np.float32),
            "is_frame": np.array([is_frame], dtype=np.float32),
            "pos": np.array([pos_c, pos_v], dtype=np.int64),
            "kc": np.stack([state_c["k"], state_v["k"]]),
            "vc": np.stack([state_c["v"], state_v["v"]]),
        })
        state_c["k"], state_c["v"] = k_out[0], v_out[0]
        state_v["k"], state_v["v"] = k_out[1], v_out[1]
        return z[0].astype(np.float32), z[1].astype(np.float32)

    def _new_state(self):
        A = self.hp.get("apps", 12)
        H = self.hp["heads"]
        dh = self.hp["d"] // H
        state = {
            "k": np.zeros((A, H, self.cap, dh), dtype=np.float16),
            "v": np.zeros((A, H, self.cap, dh), dtype=np.float16),
        }
        if os.environ.get("VIBETYPE_NEUTTS_IO_BINDING"):
            sess = self._sess["backbone_step"]
            state["io_binding"] = sess.io_binding()
            state["z_buf"] = np.zeros((128,), dtype=np.float32)
            state["scratch"] = {}
        return state

    def generate(self, text_units, voice_y, voice_stream, lang="en", seed=0):
        """Full CPU-path generation. Returns (frames_x [n,96], stream list)."""
        hp = self.hp
        with self._lock:
            return self._generate_locked(text_units, voice_y, voice_stream, lang, seed)

    def _generate_locked(self, text_units, voice_y, voice_stream, lang, seed):
        hp = self.hp
        draws = _Draws(seed)
        li = hp["languages"].index(lang) if lang in hp["languages"] else 0
        prefix = [hp["lang0"] + li, hp["timestamps"]]
        # voice units are encoded inside the .mtv stream already; text ids for
        # the prompt need voice *units* — callers pass them via voice_y meta?
        # V1 contract: caller supplies target units; voice units come from the
        # .mtv sidecar via engine wrapper (neutts_onnx_engine handles prompt
        # construction). Here we accept pre-built text ids instead:
        raise NotImplementedError(
            "Use NeuTTSOnnxRuntime.generate_with_ids (see neutts_onnx_engine).")

    def generate_with_ids(self, prefix, text_all_ids, voice_y, voice_stream,
                          n_target_units, seed=0, voice_text_len=0):
        """Generation with pre-built prompt ids (engine layer owns frontend).

        text_all_ids = text_ids(voice_units + target_units).
        voice_text_len = len(text_ids(voice_units)) for the zv branch head.
        Returns frames_x [n,96] float32 (post-processed decoder latents are
        produced by decode()).
        """
        hp = self.hp
        with self._lock:
            return self._gen_locked(prefix, text_all_ids, voice_y, voice_stream,
                                    n_target_units, seed, voice_text_len)

    def _gen_locked(self, prefix, text_all, voice_y, voice_stream,
                    n_target_units, seed, voice_text_len):
        hp = self.hp
        draws = _Draws(seed)
        rx = self.x_of_y(np.asarray(voice_y, dtype=np.float32))
        timed = bool(np.any(voice_stream >= 0))
        stream = [int(c) for c in voice_stream]

        # ref-gap split index e (last END event), as in run()
        e = -1
        if hp["ref_gap"] and timed:
            for i, c in enumerate(stream):
                if END0 <= c < DUR0:
                    e = i
        upto = e + 1 if e >= 0 else len(stream)

        # head elems: prefix + text + BOS
        head = list(prefix) + list(text_all)
        bos_pos = len(head)

        def stream_elems(upto_n, fi_start=0):
            elems = []
            fi = fi_start
            for i in range(upto_n):
                c = stream[i]
                if c == -1:
                    elems.append((0, rx[fi], 0.0, 1.0))
                    fi += 1
                else:
                    elems.append((hp["ev0"] + c, None, 0.0, 0.0))
            return elems, fi

        head_elems = [(t, None, 0.0, 0.0) for t in head] + [(0, None, 1.0, 0.0)]

        state_c = self._new_state()
        state_v = self._new_state()
        fi_c = [0]

        def run_elems(state, elems, pos0):
            z = None
            for j, (tok, x, bos, is_frame) in enumerate(elems):
                xx = np.zeros(hp["xdim"], dtype=np.float32) if x is None else x
                z = self._step(state, tok, xx, bos, is_frame, pos0 + j)
            return z, pos0 + len(elems)

        def run_prefill(state, elems):
            """Batch prefill via backbone_prefill graph when available and the
            sequence fits; else per-position stepping. Returns (z, new_pos).
            Only valid from a fresh (pos 0) state — callers guarantee this."""
            if self._prefill is not None and len(elems) <= self._prefill_seq:
                T = self._prefill_seq
                ids = np.zeros(T, dtype=np.int64)
                xs = np.zeros((T, hp["xdim"]), dtype=np.float32)
                bosv = np.zeros(T, dtype=np.float32)
                for j, (tok, x, bos, is_frame) in enumerate(elems):
                    ids[j] = tok
                    if x is not None:
                        xs[j] = x
                    bosv[j] = bos
                z, k_out, v_out = self._prefill.run(None, {
                    "ids": ids, "xs": xs, "bos": bosv,
                    "lengths": np.array([len(elems)], dtype=np.int64)})
                state["k"], state["v"] = k_out, v_out
                # (IO-binding path rebinds pointers per call from state arrays,
                # so the numpy KV written above is picked up automatically.)
                return z.astype(np.float32), len(elems)
            return run_elems(state, elems, 0)

        # prefill c: head + voice stream[0..upto]
        tail_elems, fi_end = stream_elems(upto)
        zc, pos_c = run_prefill(state_c, head_elems + tail_elems)
        # prefill v: head only (shared-KV equivalent)
        zv, pos_v = run_prefill(state_v, head_elems)

        def guide(zc_, zv_):
            # text==1.0 -> use_t False in Mini 1 defaults; general form kept.
            if hp["text"] != 1.0:
                raise NotImplementedError("text CFG branch (t) not in ONNX V1")
            return zc_ + hp["voice"] * (zc_ - zv_)

        # ref-gap draw (mirrors draw_gap; pause stand-ins empty in this path)
        g = 0
        until = 0.0
        if e >= 0:
            zg = guide(zc, zv)
            lg, _lc = self._sess["event_head"].run(
                None, {"zg": zg, "zc": zc})
            et = max(hp["event_temp"], 1e-4)
            nd = DUR_MAX + 1
            lvals = [float(lg[DUR0 + i]) / et for i in range(nd)]
            g = _gumbel_argmax(lvals, draws.q(nd))
            end_s = fi_end * F_SEC + (stream[e] - END0) * RES_SEC
            P = end_s + g * RES_SEC
            kept = min(len(rx), int(math.floor(P / F_SEC + 1e-6)))
            until = round((P - kept * F_SEC) / RES_SEC) * RES_SEC
            # append tail: [DUR0+g] + frames fi_end..kept-1
            tail = [(hp["ev0"] + DUR0 + g, None, 0.0, 0.0)]
            for i in range(fi_end, kept):
                tail.append((0, rx[i], 0.0, 1.0))
            zc, pos_c = run_elems(state_c, tail, pos_c)
            # v branch only appends pause stand-ins (none here) -> zv unchanged

        gram = _Grammar(n_target_units, timed, until=until)
        if e >= 0:
            gram.phase = _Grammar.PAUSE
        sq = math.sqrt(hp["temp"])
        out_frames = []
        nfr = 0
        step = 0
        max_frames = int(hp["max_frames_cap"])
        while True:
            zg = guide(zc, zv)
            eps = draws.eps(hp["xdim"])
            x0 = (eps * sq).astype(np.float32)
            lg, lc = self._sess["event_head"].run(None, {"zg": zg, "zc": zc})
            lg = lg.copy()
            if hp["event_temp"] != 1.0:
                lg = lg / max(hp["event_temp"], 1e-4)
            forced, al = gram.allowed(nfr)
            if forced >= 0:
                c = forced
            else:
                if hp["dur_floor"] and gram.phase == _Grammar.STRESS and gram.done == 0:
                    for i in range(hp["dur_floor"]):
                        al[DUR0 + i] = 0
                q = draws.q(NE)
                c = _gumbel_argmax(list(lg), q, [bool(a) for a in al])
            if c == EOS:
                break
            if c == FRAME:
                xf = self._sess["flow_head"].run(None, {"zg": zg, "x0": x0})[0]
                out_frames.append(xf.copy())
                nfr += 1
                el = (0, xf.copy(), 0.0, 1.0)
                if nfr >= max_frames:
                    break
            else:
                gram.advance(c, nfr)
                el = (hp["ev0"] + c, None, 0.0, 0.0)
            # merged forced events (non-trace production path, MERGED=2).
            # C++ draws eps per merged element (draws.eps(++step, ...)) even
            # though unused — consuming it keeps the eps stream in sync.
            els = [el]
            eos_now = False
            while len(els) < 2:
                nx, _al = gram.allowed(nfr)
                if nx < 0:
                    break
                draws.eps(hp["xdim"])
                step += 1
                if nx == EOS:
                    eos_now = True
                    break
                gram.advance(nx, nfr)
                els.append((hp["ev0"] + nx, None, 0.0, 0.0))
            if eos_now:
                break
            for tok_, x_, bos_, isf_ in els:
                xx = np.zeros(hp["xdim"], dtype=np.float32) if x_ is None else x_
                zc, zv = self._step_dual(state_c, state_v, tok_, xx, bos_, isf_, pos_c, pos_v)
                pos_c += 1; pos_v += 1
            step += 1
            if step > 4 * max_frames:
                break

        frames_x = (np.stack(out_frames) if out_frames
                    else np.zeros((0, hp["xdim"]), dtype=np.float32))
        return frames_x

    def decode(self, frames_x):
        """x frames [n,96] -> audio [n*1920] via post + y_of_x + decoder batch."""
        if len(frames_x) == 0:
            return np.zeros(0, dtype=np.float32)
        y = self.y_of_x(np.asarray(frames_x, dtype=np.float32))
        y = self.post(y)
        sess = self._sess["minidec_batch"]
        # minidec_batch export is fixed-frame (375). Chunk into <=375 blocks,
        # decoding each from a fresh state would click at boundaries — V1:
        # single-shot requires n<=375 (30 s cap by construction). Longer
        # inputs are refused by the caller splitting sentences.
        lat = y.astype(np.float32)
        if len(lat) > sess.get_inputs()[0].shape[0]:
            raise ValueError(
                f"decoder batch graph is fixed at {sess.get_inputs()[0].shape[0]} frames; "
                "split text into sentences (engine does this).")
        # Pad to graph frame count with zeros (extra frames decode to near-silence tail, trimmed by caller via n*1920)
        want = sess.get_inputs()[0].shape[0]
        n = len(lat)
        if n < want:
            lat = np.pad(lat, ((0, want - n), (0, 0)))
        audio = sess.run(None, {"latents": lat})[0]
        return audio[: n * 1920].astype(np.float32)

    def encode_pcm(self, pcm):
        """Voice encoder: PCM @24k -> y latents [frames, 512] (fixed 50-frame graph)."""
        sess = self._sess["voice_encoder"]
        want = sess.get_inputs()[0].shape[0]
        pcm = np.asarray(pcm, dtype=np.float32)
        if len(pcm) > want:
            pcm = pcm[:want]
        elif len(pcm) < want:
            pcm = np.pad(pcm, (0, want - len(pcm)))
        return sess.run(None, {"pcm": pcm})[0].astype(np.float32)
