# core/audio_enhance.py
"""Optional pre-transcription speech cleanup with NVIDIA NemotronLabs RE-USE.

Runs the SEMamba GGUF quant through speech.cpp (`bin/speech_cpp/speech.exe`)
as a subprocess, mirroring how whisper.cpp is invoked in core/transcription.py.
Audio is resampled to 16 kHz first: the model is ~6x faster there and 16 kHz
is Whisper's native rate. On any failure (missing binary/model, bad audio,
nonzero exit) callers fall back to the original recording.
"""
import os
import subprocess
import wave

import numpy as np

from core.utils import get_resource_path

TARGET_RATE = 16000
_MODEL_FILENAME = "NVIDIA-NemotronLabs-RE-USE-10M-F32.gguf"


def _exe_path():
    return get_resource_path(os.path.join("bin", "speech_cpp", "speech.exe"))


def _model_path():
    return get_resource_path(os.path.join("models", "enhance", _MODEL_FILENAME))


def enhancement_available():
    """True when both the speech.cpp binary and the RE-USE GGUF are present."""
    return os.path.exists(_exe_path()) and os.path.exists(_model_path())


def _read_wav_mono_f32(path):
    with wave.open(path, "rb") as wf:
        rate = wf.getframerate()
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())
    if sampwidth == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sampwidth == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth}")
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return rate, data


def _resample_to_16k(rate, data):
    if rate == TARGET_RATE or data.size == 0:
        return data
    # Cheap anti-alias prefilter when downsampling (boxcar of the decimation
    # ratio), so high-frequency noise doesn't fold into the speech band.
    ratio = rate / TARGET_RATE
    if ratio > 1:
        window = int(np.ceil(ratio))
        if window > 1 and data.size > window:
            data = np.convolve(data, np.ones(window, dtype=np.float32) / window, mode="same")
    n_out = max(1, int(round(data.size * TARGET_RATE / rate)))
    xp = np.arange(data.size, dtype=np.float64)
    xnew = np.linspace(0, data.size - 1, n_out)
    return np.interp(xnew, xp, data).astype(np.float32)


def _trim_and_normalize(data, rate=TARGET_RATE, target_rms_db=-20.0, max_gain_db=12.0):
    """Trim leading/trailing silence and boost quiet speech toward -20 dBFS RMS.

    Helps far-field webcam mics reach Whisper at a sane level without
    pumping pure noise excessively (gain capped, peak-limited).
    """
    if data.size == 0:
        return data
    peak = float(np.max(np.abs(data)))
    if peak <= 0:
        return data
    # Trim below -45 dB relative to peak, keeping 100 ms of context.
    thresh = peak * (10 ** (-45.0 / 20.0))
    idx = np.flatnonzero(np.abs(data) > thresh)
    if idx.size:
        pad = int(0.1 * rate)
        start = max(0, int(idx[0]) - pad)
        end = min(data.size, int(idx[-1]) + pad + 1)
        data = data[start:end]
    rms = float(np.sqrt(np.mean(data ** 2))) if data.size else 0.0
    if rms > 0:
        target_rms = 10 ** (target_rms_db / 20.0)
        gain = target_rms / rms
        max_gain = 10 ** (max_gain_db / 20.0)
        gain = min(max(gain, 1.0), max_gain)  # boost only, capped
        peak_after = float(np.max(np.abs(data))) * gain
        if peak_after > 0.99:
            gain *= 0.99 / peak_after
        data = data * np.float32(gain)
    return data.astype(np.float32)


def _write_wav_mono_16k(path, data):
    pcm = np.clip(data, -1.0, 1.0)
    pcm16 = (pcm * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(TARGET_RATE)
        wf.writeframes(pcm16.tobytes())


def enhance_audio_file(src_path, dst_path=None):
    """Enhance `src_path` and return the enhanced file path, or None on failure."""
    exe = _exe_path()
    model = _model_path()
    if not (os.path.exists(exe) and os.path.exists(model)):
        print("[Enhance] RE-USE not available (missing speech.exe or GGUF model); using original audio.")
        return None

    src_abs = os.path.abspath(src_path)
    if dst_path is None:
        base, _ext = os.path.splitext(src_abs)
        dst_path = base + "_enhanced.wav"
    tmp16 = dst_path + ".in16k.wav"

    try:
        rate, data = _read_wav_mono_f32(src_abs)
        prepared = _trim_and_normalize(_resample_to_16k(rate, data))
        _write_wav_mono_16k(tmp16, prepared)

        print(f"[Enhance] Cleaning audio with NemotronLabs RE-USE: {src_abs}")
        result = subprocess.run(
            [exe, "enhance", model, "-o", os.path.abspath(dst_path), tmp16],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
            cwd=os.path.dirname(exe),
        )
        if result.returncode != 0 or not os.path.exists(dst_path):
            print(f"[Enhance] Failed (exit {result.returncode}): {(result.stderr or result.stdout).strip()[:300]}")
            return None
        print("[Enhance] Done.")
        return dst_path
    except Exception as e:
        print(f"[Enhance] Error: {e}")
        return None
    finally:
        if os.path.exists(tmp16):
            try:
                os.remove(tmp16)
            except OSError:
                pass
