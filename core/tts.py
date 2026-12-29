# core/tts.py

import threading
from pathlib import Path

import pythoncom
import win32com.client
import simpleaudio as sa
from openai import OpenAI
import pyaudio
import numpy as np
import wave
import os
import webbrowser
import time
import json
import logging
import re
import queue
import unicodedata
import sounddevice as sd

from core.zipvoice_manager import (
    list_builtin_samples,
    resolve_prompt_from_config,
)

from core.config_manager import load_config, save_config
from core.utils import get_resource_path
from kokoro_tts.kokoro_tts import KokoroTTS, SAMPLE_RATE as KOKORO_SAMPLE_RATE
from piper_tts.piper_tts import PiperTTS
from core.zipvoice_runner import synthesize_with_subprocess

# --- Globals ---
sapi_initialization_event = threading.Event()
available_sapi_voices_cache = []
kokoro_tts_instance = None
piper_tts_instance = None
logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# --- TTS Queue and Interrupt Handling ---
tts_queue = queue.Queue(maxsize=100)
tts_interrupt_event = threading.Event()
current_playback = None
tts_playback_lock = threading.Lock() # Lock to ensure sequential playback

# perf_counter() when the last dictation recording stopped, set by
# core.app_state via note_dictation_stopped(). Lets the first-audio log line
# report end-to-end latency (hotkey stop -> enhance -> transcribe -> first
# spoken audio) instead of only the TTS-local duration.
_dictation_stop_perf = None


def note_dictation_stopped(at=None):
    """Record when dictation stopped (called from app_state stop branch)."""
    global _dictation_stop_perf
    _dictation_stop_perf = time.perf_counter() if at is None else at


def _consume_dictation_stop_age():
    """Seconds since dictation stopped (once), or None if unset/stale (>5 min)."""
    global _dictation_stop_perf
    stopped_at = _dictation_stop_perf
    _dictation_stop_perf = None
    if stopped_at is None:
        return None
    age = time.perf_counter() - stopped_at
    return age if 0 <= age < 300 else None

def stop_speech():
    """Stops the current speech and clears the queue."""
    global current_playback
    tts_interrupt_event.set()
    if current_playback:
        current_playback.stop()
    # Clear the queue
    while not tts_queue.empty():
        try:
            tts_queue.get_nowait()
        except queue.Empty:
            continue
    logger.info("Speech interrupted and queue cleared.")

def _play_audio(audio_data, sample_rate, sample_width):
    """Plays audio data using simpleaudio and handles interruption."""
    global current_playback
    if tts_interrupt_event.is_set():
        return

    try:
        wave_obj = sa.WaveObject(audio_data, num_channels=1, bytes_per_sample=sample_width, sample_rate=sample_rate)
        current_playback = wave_obj.play()
        current_playback.wait_done()
    except Exception as e:
        logger.error(f"Error playing audio: {e}")
    finally:
        current_playback = None

# --- Private Helpers (Initialization with Fallback) ---

def _initialize_kokoro_tts():
    """Initializes the Kokoro TTS instance."""
    global kokoro_tts_instance
    if kokoro_tts_instance is not None:
        return

    logger.info("Attempting to initialize Kokoro TTS...")
    try:
        config = load_config()
        kokoro_config = config.get('tts_providers', {}).get('Kokoro TTS', {})
        hardware_config = config.get('hardware', {})
        kokoro_tts_instance = KokoroTTS(
            model_dir=get_resource_path("models/kokoro"),
            model_file=kokoro_config.get('model_file'),
            execution_provider=hardware_config.get('kokoro_execution_provider', 'CPU')
        )
        logger.info("Kokoro TTS initialized successfully.")
    except Exception as e:
        logger.error(f"FATAL: Could not initialize Kokoro TTS engine: {e}")
        kokoro_tts_instance = None

def _initialize_piper_tts():
    """Initializes the Piper TTS instance."""
    global piper_tts_instance
    if piper_tts_instance is not None:
        return

    logger.info("Attempting to initialize Piper TTS...")
    config = load_config()
    piper_config = config.get('tts_providers', {}).get('Piper TTS', {})
    hardware_config = config.get('hardware', {})
    model_file = piper_config.get('model')

    if not model_file:
        logger.warning("No Piper model configured.")
        return

    model_path = get_resource_path(os.path.join("models", "piper", model_file))
    preferred_provider = hardware_config.get('piper_execution_provider', 'CPU')

    try:
        piper_tts_instance = PiperTTS(
            model_path=model_path,
            execution_provider=preferred_provider
        )
    except Exception as e:
        logger.error(f"FATAL: Could not initialize Piper TTS engine: {e}")
        piper_tts_instance = None


def _speak_zipvoice(text: str, config: dict, device_index: int = None):
    """Run ZipVoice synthesis in the dedicated .venv_zipvoice environment."""

    zipvoice_config = config.get('tts_providers', {}).get('ZipVoice TTS', {})
    if not zipvoice_config.get('enabled'):
        logger.error("ZipVoice TTS is disabled in the current configuration.")
        return

    try:
        prompt = resolve_prompt_from_config(zipvoice_config)
    except Exception as exc:
        logger.error("Failed to resolve ZipVoice prompt assets: %s", exc)
        return

    try:
        audio, sample_rate = synthesize_with_subprocess(
            text,
            zipvoice_config,
            prompt,
            project_root=PROJECT_ROOT,
        )
    except FileNotFoundError as exc:
        logger.error("%s", exc)
        return
    except RuntimeError as exc:
        logger.error("ZipVoice subprocess error: %s", exc)
        return
    except Exception as exc:  # pragma: no cover - defensive logging
        logger.error("Unexpected ZipVoice failure: %s", exc, exc_info=True)
        return

    if audio.size == 0:
        logger.warning("ZipVoice returned empty audio output.")
        return

    if tts_interrupt_event.is_set():
        logger.info("Speech request cancelled before playback.")
        return

    _play_samples_float(audio, sample_rate, device_index=device_index, label="ZipVoice")


def _play_samples_float(samples, sample_rate, device_index=None, label="TTS"):
    """Play float32 mono samples on the selected device with interrupt checks."""
    playback = samples.astype(np.float32) if samples.dtype != np.float32 else samples
    stream_kwargs = {
        "samplerate": sample_rate,
        "channels": 1,
        "dtype": 'float32',
    }
    if device_index is not None:
        stream_kwargs["device"] = device_index
    try:
        with sd.OutputStream(**stream_kwargs) as stream:
            chunk_samples = max(sample_rate // 4, 1)
            cursor = 0
            while cursor < playback.size:
                if tts_interrupt_event.is_set():
                    logger.info(f"{label} playback interrupted.")
                    break
                end = min(cursor + chunk_samples, playback.size)
                stream.write(playback[cursor:end])
                cursor = end
    except Exception as exc:
        logger.warning(f"{label} playback via sounddevice failed: {exc}. Falling back to buffered audio.")
        pcm16 = (np.clip(playback, -1.0, 1.0) * np.iinfo(np.int16).max).astype(np.int16)
        _play_audio(pcm16.tobytes(), sample_rate, 2)


def _resolve_pocket_voice(voice):
    """Map a configured Pocket voice to a builtin name or an embedding/audio file path."""
    if not voice:
        return "alba"
    candidates = [
        voice,
        get_resource_path(os.path.join("models", "pocket_voices", voice)),
        get_resource_path(os.path.join("models", "pocket_voices", voice + ".safetensors")),
        get_resource_path(os.path.join("models", "pocket_voices", voice + ".wav")),
    ]
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return voice


def _speak_pocket_grouped(text, voice, hf_token, device_index, t0):
    """Progressive sentence-grouped playback (streaming toggle OFF).

    A producer thread batch-synthesizes sentence groups (1, then 2, then 3
    sentences) into a bounded queue while this thread plays them back, so
    synthesis runs ahead of playback and audio is gapless — unlike frame
    streaming, whose bursty chunk arrivals can underrun and glitch.
    Returns True if playback was handled (played or interrupted mid-way),
    False if synthesis failed before the first audio (caller falls back).
    """
    from core import pocket_onnx_engine as _poe

    result_queue = queue.Queue(maxsize=4)
    sentinel = object()
    error_box = {}

    def _put(item):
        while not tts_interrupt_event.is_set():
            try:
                result_queue.put(item, timeout=0.2)
                return True
            except queue.Full:
                continue
        return False

    def _producer():
        try:
            for samples, sr in _poe.synthesize_sentence_groups(text, voice, hf_token=hf_token):
                if tts_interrupt_event.is_set():
                    break
                if not _put((samples, sr)):
                    break
        except Exception as exc:  # noqa: BLE001
            error_box["error"] = exc
        finally:
            try:
                result_queue.put(sentinel, timeout=2)
            except queue.Full:
                pass

    producer_thread = threading.Thread(target=_producer, daemon=True, name="pocket-grouped-producer")
    producer_thread.start()
    try:
        first = result_queue.get()
    except Exception:
        return False
    if first is sentinel:
        if "error" in error_box:
            logger.warning("Pocket grouped synthesis failed (%s); falling back.", error_box["error"])
        return False
    samples, sr = first
    age = _consume_dictation_stop_age()
    since = f" ({age:.2f}s since dictation stop)" if age is not None else ""
    logger.info(f"Pocket ONNX first audio in {time.perf_counter() - t0:.2f}s{since} [sentence-grouped]")
    played_samples = len(samples)
    interrupted = False
    with sd.OutputStream(samplerate=sr, channels=1, dtype='float32', device=device_index) as stream:
        stream.write(samples.astype(np.float32))
        while True:
            if tts_interrupt_event.is_set():
                logger.info("Pocket TTS playback interrupted.")
                interrupted = True
                break
            try:
                item = result_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is sentinel:
                break
            chunk_samples, _chunk_sr = item
            stream.write(chunk_samples.astype(np.float32))
            played_samples += len(chunk_samples)
    producer_thread.join(timeout=3)
    if "error" in error_box and not interrupted:
        logger.warning("Pocket grouped synthesis error after playback start: %s", error_box["error"])
    logger.info(
        f"Pocket ONNX streamed {played_samples / float(sr):.1f}s audio "
        f"in {time.perf_counter() - t0:.2f}s [sentence-grouped]"
    )
    return True


def _speak_pocket(text: str, config: dict, device_index: int = None):
    """Speak via Pocket TTS: ONNX bundle streamed (preferred), torch worker fallback."""
    pocket_config = config.get('tts_providers', {}).get('Pocket TTS', {})
    if not pocket_config.get('enabled'):
        logger.error("Pocket TTS is disabled in the current configuration.")
        return
    voice = _resolve_pocket_voice(pocket_config.get('voice', 'alba'))
    hf_token = pocket_config.get('hf_token', '')
    _t0 = time.perf_counter()
    # Streaming toggle OFF: progressive sentence-grouped playback (gapless,
    # producer thread synthesizes ahead). Falls back through on early failure.
    if not pocket_config.get('streaming', True):
        try:
            from core import pocket_onnx_engine as _poe_check
            if _poe_check.pocket_onnx_available() and _speak_pocket_grouped(text, voice, hf_token, device_index, _t0):
                return
        except Exception as exc:
            logger.warning("Pocket grouped playback failed (%s); falling back.", exc)
    # Preferred: in-process ONNX bundle, streamed chunk-by-chunk so first
    # audio plays in well under a second (warm) instead of waiting for the
    # full synthesis (measured 4.6s+ for a 9s utterance, ~12s cold).
    try:
        from core import pocket_onnx_engine as _poe
        if _poe.pocket_onnx_available():
            _gen = _poe.synthesize_stream(text, voice, hf_token=hf_token)
            try:
                _first_chunk, _sr = next(_gen)
            except StopIteration:
                _first_chunk, _sr = None, 24000
            if _first_chunk is not None:
                _age = _consume_dictation_stop_age()
                _since = f" ({_age:.2f}s since dictation stop)" if _age is not None else ""
                logger.info(f"Pocket ONNX first audio in {time.perf_counter() - _t0:.2f}s{_since}")
                _played_samples = len(_first_chunk)
                try:
                    with sd.OutputStream(samplerate=_sr, channels=1, dtype='float32', device=device_index) as _stream:
                        _stream.write(_first_chunk.astype(np.float32))
                        for _chunk, _chunk_sr in _gen:
                            if tts_interrupt_event.is_set():
                                logger.info("Pocket TTS playback interrupted.")
                                break
                            _stream.write(_chunk.astype(np.float32))
                            _played_samples += len(_chunk)
                finally:
                    # Release the ONNX synth lock promptly on interrupt/EOF.
                    _gen.close()
                logger.info(
                    f"Pocket ONNX streamed {_played_samples / float(_sr):.1f}s audio "
                    f"in {time.perf_counter() - _t0:.2f}s"
                )
                return
            logger.warning("Pocket ONNX stream produced no audio; falling back to worker.")
    except Exception as exc:
        logger.warning("Pocket ONNX streaming failed (%s); falling back to worker.", exc)
    # Fallback: persistent torch worker in .venv_pocket (batch synth, then play).
    samples = None
    sample_rate = 24000
    try:
        from core.pocket_engine import get_pocket_worker
        worker = get_pocket_worker()
        samples, sample_rate = worker.synthesize(text, voice, hf_token=hf_token)
    except Exception as exc:
        logger.error("Pocket TTS failure: %s", exc)
        return
    _age = _consume_dictation_stop_age()
    _since = f" ({_age:.2f}s since dictation stop)" if _age is not None else ""
    logger.info(f"Pocket worker first audio in {time.perf_counter() - _t0:.2f}s{_since}")
    if tts_interrupt_event.is_set():
        return
    _play_samples_float(samples, sample_rate, device_index=device_index, label="Pocket TTS")


def _spawn_test_task(body, on_done=None):
    """Run a Settings test task under the playback lock (serializes with queued
    speech so tests cannot overlap normal TTS) and fire on_done afterwards."""
    def runner():
        with tts_playback_lock:
            try:
                # Test tasks run outside _tts_worker (which normally clears a
                # stale interrupt flag). Without this, one Ctrl+Alt+I / double
                # interrupt poisons every later test: speech aborts instantly
                # with "playback interrupted" and no sound or error shown.
                tts_interrupt_event.clear()
                body()
            except Exception as exc:
                logger.error(f"TTS test failed: {exc}", exc_info=True)
                _report_tts_error(f"Test voice failed: {exc}")
            finally:
                if on_done:
                    try:
                        on_done()
                    except Exception:
                        pass
    threading.Thread(target=runner, daemon=True).start()

def test_pocket_voice(text: str, pocket_config: dict, device_index: int = None, on_done=None):
    """Test Pocket TTS settings (ONNX streamed, worker fallback)."""
    def task():
        config = load_config()
        config.setdefault('tts_providers', {}).setdefault('Pocket TTS', {}).update(pocket_config)
        config['tts_providers']['Pocket TTS']['enabled'] = True
        _speak_pocket(text, config, device_index=device_index)

    _spawn_test_task(task, on_done)


def test_zipvoice_voice(text: str, zipvoice_config: dict, device_index: int = None, on_done=None):
    """Test the current ZipVoice settings using a temporary session."""

    def task():
        config = load_config()
        config.setdefault('tts_providers', {}).setdefault('ZipVoice TTS', {}).update(zipvoice_config)
        config['tts_providers']['ZipVoice TTS']['enabled'] = True
        _speak_zipvoice(text, config, device_index=device_index)

    _spawn_test_task(task, on_done)

def _sapi_worker():
    """A dedicated worker for caching SAPI voices."""
    global available_sapi_voices_cache
    speaker = None
    try:
        pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        voices = speaker.GetVoices()
        available_sapi_voices_cache = [(voices.Item(i).GetDescription(), i) for i in range(voices.Count)]
    except Exception as e:
        logger.error(f"FATAL: Could not initialize SAPI voice engine: {e}")
    finally:
        sapi_initialization_event.set()
        if speaker: pythoncom.CoUninitialize()

# --- Public API ---

def get_available_sapi_voices():
    if not sapi_initialization_event.wait(timeout=10.0):
        logger.warning("SAPI voice cache initialization timed out.")
    return available_sapi_voices_cache or []

def get_kokoro_languages():
    _initialize_kokoro_tts()
    return kokoro_tts_instance.list_languages() if kokoro_tts_instance else []

def get_kokoro_voices(language_name: str = None):
    _initialize_kokoro_tts()
    return kokoro_tts_instance.list_voices(language_name) if kokoro_tts_instance else []

def get_kokoro_models():
    _initialize_kokoro_tts()
    return kokoro_tts_instance.list_models() if kokoro_tts_instance else []

def get_piper_model_files():
    models_path = get_resource_path("models/piper")
    if not os.path.exists(models_path):
        return []
    return [f for f in os.listdir(models_path) if f.endswith('.onnx')]

def get_voices_for_piper_model(model_file: str):
    if not model_file:
        return []
    try:
        model_path = get_resource_path(os.path.join("models", "piper", model_file))
        config_path = f"{model_path}.json"
        with open(config_path, 'r', encoding='utf-8') as fp:
            config = json.load(fp)
        speaker_map = config.get('speaker_id_map', {})
        return list(speaker_map.keys())
    except Exception as e:
        logger.error(f"Could not load voices for model {model_file}: {e}")
        return []


def get_zipvoice_samples():
    """Expose bundled ZipVoice samples for the settings UI."""

    return list_builtin_samples()

def get_output_devices():
    pa = pyaudio.PyAudio()
    devices = {}
    try:
        for i in range(pa.get_device_count()):
            dev_info = pa.get_device_info_by_index(i)
            if dev_info['maxOutputChannels'] > 0:
                devices[f"{i}: {dev_info['name']}"] = i
    except Exception as e:
        logger.error(f"Could not query audio devices: {e}")
        return {"No devices found": -1}
    finally:
        pa.terminate()
    return devices

def get_output_device_details():
    """Returns [{index, name, hostapi}] for every PyAudio output device."""
    pa = pyaudio.PyAudio()
    details = []
    try:
        for i in range(pa.get_device_count()):
            dev_info = pa.get_device_info_by_index(i)
            if dev_info['maxOutputChannels'] > 0:
                try:
                    hostapi = pa.get_host_api_info_by_index(dev_info['hostApi'])['name']
                except Exception:
                    hostapi = ""
                details.append({"index": i, "name": dev_info['name'], "hostapi": hostapi})
    except Exception as e:
        logger.error(f"Could not query audio output device details: {e}")
    finally:
        pa.terminate()
    return details

def get_default_output_device_index():
    pa = None
    try:
        pa = pyaudio.PyAudio()
        return pa.get_default_output_device_info()['index']
    except Exception:
        return None
    finally:
        if pa is not None:
            pa.terminate()

def resolve_output_device_index(config):
    """Resolve configured output device by (name, host API) -> name -> raw index."""
    audio_cfg = config.get('audio', {}) if isinstance(config, dict) else {}
    saved_name = audio_cfg.get('output_device_name')
    saved_index = audio_cfg.get('output_device_index')
    if saved_name:
        saved_hostapi = audio_cfg.get('output_device_hostapi')
        try:
            details = get_output_device_details()
            for d in details:
                if d['name'] == saved_name and (not saved_hostapi or d['hostapi'] == saved_hostapi):
                    return d['index']
            for d in details:
                if d['name'] == saved_name:
                    return d['index']
            logger.warning(f"Saved output device {saved_name!r} not found; falling back to saved index {saved_index}")
        except Exception as e:
            logger.warning(f"Output device resolution by name failed ({e}); falling back to saved index")
    return saved_index

def play_test_sound(device_index=None):
    speak_text("This is a test of the text to speech system.", override_device_index=device_index)

def trigger_kokoro_model_download():
    """Triggers the download of Kokoro TTS models in a separate thread."""
    def task():
        logger.info("Starting Kokoro TTS model download...")
        _initialize_kokoro_tts()
        if kokoro_tts_instance:
            kokoro_tts_instance.download_models()
            logger.info("Kokoro TTS model download finished.")
        else:
            logger.warning("Kokoro TTS instance not available. Download failed.")
    _spawn_test_task(task, on_done)

def trigger_kokoro_benchmark():
    """Triggers a Kokoro TTS benchmark run."""
    def task():
        _initialize_kokoro_tts()
        if kokoro_tts_instance:
            kokoro_tts_instance.run_benchmark()
    _spawn_test_task(task, on_done)

def open_benchmark_folder():
    """Opens the benchmark folder in the system's file explorer."""
    path = get_resource_path("benchmarks")
    try:
        os.makedirs(path, exist_ok=True)
        webbrowser.open(path)
    except Exception as e:
        logger.error(f"Could not open benchmarks folder: {e}")

def _get_kokoro_voice_or_embedding_from_config(kokoro_config):
    """Helper to get the currently configured Kokoro voice, which may be a blend."""
    if not kokoro_tts_instance:
        _initialize_kokoro_tts()
    if not kokoro_tts_instance:
        logger.error("Kokoro TTS instance is not available.")
        return None

    voice_or_embedding = None
    if kokoro_config.get('enable_voice_blending', False):
        components = []
        if kokoro_config.get('voice'):
            components.append({'voice': kokoro_config['voice'], 'weight': kokoro_config.get('voice_weight_1', 1.0)})
        if kokoro_config.get('enable_voice_2') and kokoro_config.get('voice_2'):
            components.append({'voice': kokoro_config['voice_2'], 'weight': kokoro_config.get('voice_weight_2', 1.0)})
        if kokoro_config.get('enable_voice_3') and kokoro_config.get('voice_3'):
            components.append({'voice': kokoro_config['voice_3'], 'weight': kokoro_config.get('voice_weight_3', 1.0)})
        if kokoro_config.get('enable_voice_4') and kokoro_config.get('voice_4'):
            components.append({'voice': kokoro_config['voice_4'], 'weight': kokoro_config.get('voice_weight_4', 1.0)})
        if kokoro_config.get('enable_voice_5') and kokoro_config.get('voice_5'):
            components.append({'voice': kokoro_config['voice_5'], 'weight': kokoro_config.get('voice_weight_5', 1.0)})

        if components:
            logger.info(f"Creating a blended voice from {len(components)} components.")
            final_embedding = None
            total_weight = 0

            for component in components:
                embedding = kokoro_tts_instance.get_voice_embedding(component['voice'])
                if embedding is not None:
                    if final_embedding is None:
                        final_embedding = np.zeros_like(embedding, dtype=np.float32)
                    
                    final_embedding += embedding.astype(np.float32) * component['weight']
                    total_weight += component['weight']

            if total_weight > 0:
                final_embedding /= total_weight
                voice_or_embedding = final_embedding
            else:
                 voice_or_embedding = kokoro_config.get('voice', 'en_us_cmu_arctic_slt')
        else:
            logger.warning("Voice blending is enabled, but no voices were configured for blending. Using primary voice as fallback.")
            voice_or_embedding = kokoro_config.get('voice', 'en_us_cmu_arctic_slt')
    else:
        voice_or_embedding = kokoro_config.get('voice', 'en_us_cmu_arctic_slt')

    return voice_or_embedding

def test_sapi_voice(text: str, voice_index: int, rate: int, volume: int, on_done=None):
    def task():
        if voice_index is None:
            logger.error("No SAPI voice selected for testing.")
            return

        logger.info(f"Testing SAPI voice index {voice_index} at rate {rate} and volume {volume}...")
        try:
            pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            voices = speaker.GetVoices()
            if 0 <= voice_index < voices.Count:
                speaker.Voice = voices.Item(voice_index)
                speaker.Rate = rate
                speaker.Volume = volume
                speaker.Speak(text)
            else:
                logger.error(f"Error: SAPI voice index {voice_index} is out of range.")
        except Exception as e:
            logger.error(f"An unexpected error occurred during SAPI voice test: {e}")
        finally:
            pythoncom.CoUninitialize()
    _spawn_test_task(task, on_done)

def _play_openai_wav(data_bytes: bytes, device_index: int = None):
    """Play OpenAI WAV bytes through the selected output device."""
    import io as _io
    import wave as _wave
    with _wave.open(_io.BytesIO(data_bytes), "rb") as wf:
        sample_rate = wf.getframerate()
        channels = wf.getnchannels()
        frames = wf.readframes(wf.getnframes())
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if tts_interrupt_event.is_set():
        return
    sd.play(samples, sample_rate, device=device_index)
    sd.wait()


def test_openai_voice(text: str, voice: str, api_key: str, speed: float, device_index: int = None, model: str = "tts-1", on_done=None):
    """A dedicated function to test a specific OpenAI voice."""
    def task():
        if not api_key:
            logger.error("OpenAI API key is not set. Cannot test voice.")
            return

        logger.info(f"Testing OpenAI voice '{voice}': '{text[:50]}...'")
        try:
            client = OpenAI(api_key=api_key, timeout=30.0)
            response = client.audio.speech.create(
                model=model or "tts-1",
                voice=voice,
                input=text,
                speed=speed,
                response_format="wav",
            )
            _play_openai_wav(response.content, device_index=device_index)
        except Exception as e:
            logger.error(f"An unexpected error occurred during OpenAI voice test: {e}")
    _spawn_test_task(task, on_done)

def test_kokoro_voice(text: str, kokoro_config: dict, device_index: int = None, on_done=None):
    """A dedicated function to test a specific Kokoro voice or blend on a specific device."""
    def task():
        logger.info("--- EXECUTING LATEST test_kokoro_voice FUNCTION (v2) ---")
        _initialize_kokoro_tts()
        if not kokoro_tts_instance:
            logger.error("Kokoro TTS is not initialized. Cannot speak.")
            return

        language = kokoro_config.get('language', 'English (US)')
        voice_or_embedding = _get_kokoro_voice_or_embedding_from_config(kokoro_config)

        if voice_or_embedding is None:
            logger.error("Could not determine a voice or blend to test.")
            return

        # Improved log message
        log_message_intro = f"Testing Kokoro voice in '{language}' on device {device_index}"
        if kokoro_config.get('enable_voice_blending') and isinstance(voice_or_embedding, np.ndarray):
            logger.info(f"{log_message_intro} (blended voice): '{text[:50]}...'")
        else:
            logger.info(f"{log_message_intro} ('{kokoro_config.get('voice')}'): '{text[:50]}...' ")

        try:
            logger.info(f"Kokoro TTS using providers: {kokoro_tts_instance.kokoro.sess.get_providers()}")
            sentences = re.split(r'(?<=[.!?])\s+', text.replace('\n', ' '))
            kokoro_tts_instance.stream(sentences, language, voice_or_embedding, 1.0, device_index=device_index, interrupt_event=tts_interrupt_event)
        except Exception as e:
            logger.error(f"An unexpected error occurred during Kokoro voice test: {e}")

    _spawn_test_task(task, on_done)

def test_piper_voice(text: str, model_file: str, voice_name: str = None, length_scale: float = 1.0, device_index: int = None, on_done=None):
    """A dedicated function to test a specific Piper voice on a specific device."""
    def task():
        logger.info(f"Testing Piper model '{model_file}' with voice '{voice_name}' on device {device_index}...")
        try:
            config = load_config()
            hardware_config = config.get('hardware', {})
            model_path = get_resource_path(os.path.join("models", "piper", model_file))
            
            # Create a temporary instance for testing. The constructor now handles logging.
            piper_instance = PiperTTS(
                model_path=model_path,
                execution_provider=hardware_config.get('piper_execution_provider', 'CPU')
            )
            
            sentences = re.split(r'(?<=[.!?])\s+', text.replace('\n', ' '))
            for sentence in sentences:
                if tts_interrupt_event.is_set():
                    break
                # Use the temporary instance for streaming
                piper_instance.stream(sentence, speaker_name=voice_name, length_scale=length_scale, device_index=device_index)

        except Exception as e:
            logger.error(f"An unexpected error occurred during Piper voice test: {e}")
    _spawn_test_task(task, on_done)

def _speak_sapi(text: str, config: dict, device_index: int = None):
    try:
        sapi_config = config.get('tts_providers', {}).get('Windows SAPI', {})
        voice_index = sapi_config.get('voice_index', 0)
        rate = sapi_config.get('rate', 0)
        volume = sapi_config.get('volume', 100)
        
        pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        voices = speaker.GetVoices()
        
        if voice_index is not None and 0 <= voice_index < voices.Count:
            speaker.Voice = voices.Item(voice_index)
        else:
            logger.warning(f"Warning: SAPI voice index {voice_index} is invalid. Using default voice.")
        
        speaker.Rate = rate
        speaker.Volume = volume
        speaker.Speak(text)

    except Exception as e:
        logger.error(f"An unexpected error occurred with SAPI TTS: {e}")
    finally:
        pythoncom.CoUninitialize()

def _speak_openai(text: str, config: dict, device_index: int = None):
    try:
        openai_config = config.get('tts_providers', {}).get('OpenAI', {})
        api_key = openai_config.get('api_key')
        if not api_key:
            logger.error("OpenAI API key is not configured.")
            return

        client = OpenAI(api_key=api_key, timeout=30.0)
        voice = openai_config.get('voice', 'alloy')
        speed = openai_config.get('speed', 1.0)

        response = client.audio.speech.create(
            model=openai_config.get('model', 'tts-1'),
            voice=voice,
            input=text,
            speed=speed,
            response_format="wav",
        )
        _play_openai_wav(response.content, device_index=device_index)

    except Exception as e:
        logger.error(f"An unexpected error occurred with OpenAI TTS: {e}")

def _speak_kokoro(text: str, config: dict, device_index: int = None):
    _initialize_kokoro_tts()
    if not kokoro_tts_instance:
        logger.error("Kokoro TTS is not initialized. Cannot speak.")
        return

    try:
        logger.info(f"Kokoro TTS using providers: {kokoro_tts_instance.kokoro.sess.get_providers()}")
        kokoro_config = config.get('tts_providers', {}).get('Kokoro TTS', {})
        language = kokoro_config.get('language', 'English (US)')
        speed = kokoro_config.get('speed', 1.0)
        
        voice_or_embedding = _get_kokoro_voice_or_embedding_from_config(kokoro_config)

        if voice_or_embedding is None:
            logger.error("Could not determine a voice or blend for Kokoro TTS.")
            return

        sentences = re.split(r'(?<=[.!?])\s+', text.replace('\n', ' '))
        kokoro_tts_instance.stream(sentences, language, voice_or_embedding, speed, device_index=device_index, interrupt_event=tts_interrupt_event)
    except Exception as e:
        logger.error(f"An unexpected error occurred with Kokoro TTS: {e}")

def _speak_piper(text: str, config: dict, device_index: int = None):
    _initialize_piper_tts()
    if not piper_tts_instance:
        logger.error("Piper TTS is not initialized. Cannot speak.")
        return

    try:
        # Logging is now handled by the PiperTTS class constructor, so this is not needed.
        piper_config = config.get('tts_providers', {}).get('Piper TTS', {})
        speaker_name = piper_config.get('voice') 
        length_scale = piper_config.get('length_scale', 1.0)

        sentences = re.split(r'(?<=[.!?])\s+', text.replace('\n', ' '))
        for sentence in sentences:
            if tts_interrupt_event.is_set():
                break
            piper_tts_instance.stream(sentence, speaker_name=speaker_name, length_scale=length_scale, device_index=device_index)

    except Exception as e:
        logger.error(f"An unexpected error occurred with Piper TTS: {e}")

def _report_tts_error(message):
    """Surface a TTS failure where the user can see it (status line/toast).

    TTS runs on a background thread with no GUI handle in core/, so besides
    logging we try the registered status callback (tray/status overlay) and
    a Windows toast. Failures here must never raise.
    """
    try:
        from core.app_state import _update_status
        _update_status(f"Error: {message}")
    except Exception:
        pass
    try:
        from plyer import notification
        notification.notify(title="VibeType TTS error", message=str(message)[:200], timeout=8)
    except Exception:
        pass


def _speak_neutts(text: str, config: dict, device_index: int = None):
    """Speak via NeuTTS Mini 1 (native GGUF CPU engine, no torch).

    Streams chunks as generated (Mini 1's first audio is ~tens of ms);
    falls back to batch synthesis if the stream path fails before audio.
    Text is capped at ~30s per call by the engine, so long text is split
    at sentence boundaries.
    """
    neutts_config = config.get('tts_providers', {}).get('NeuTTS Mini 1', {})
    if not neutts_config.get('enabled'):
        logger.error("NeuTTS Mini 1 is disabled in the current configuration.")
        return
    voice = neutts_config.get('voice', 'amelia')
    hf_token = neutts_config.get('hf_token', '')
    language = neutts_config.get('language', 'en')
    seed = neutts_config.get('seed', 0)
    try:
        seed = int(seed)
    except (TypeError, ValueError):
        seed = 0
    t0 = time.perf_counter()
    try:
        from core import neutts_engine as _ne
        from core import neutts_onnx_engine as _noe
        if not _noe.neutts_onnx_available():
            if not _ne.neutts_engine_ready():
                logger.error("NeuTTS engine not installed (pip install neutts>=2).")
                return
            if not _ne.neutts_models_ready():
                logger.error(
                    "NeuTTS Mini 1 model not downloaded. Accept the licence at "
                    "https://huggingface.co/neuphonic/neutts-mini-1 with your HF account, "
                    "then download from Settings > NeuTTS."
                )
                return
        sentences = re.split(r'(?<=[.!?…])\s+|\n+', text.strip())
        sentences = [s.strip() for s in sentences if s and s.strip()] or [text]
        played_any = False
        for sentence in sentences:
            if tts_interrupt_event.is_set():
                logger.info("NeuTTS playback interrupted.")
                break
            try:
                # Batch-synthesize the whole sentence, THEN play it as one
                # continuous stream. (Playing each tiny stream chunk through
                # its own OutputStream restarted the device per chunk —
                # ~0.4s of gaps each — making speech slow and choppy.)
                # Mini 1 synth is ~10x realtime, so first-audio latency is
                # still well under a second.
                # Engine preference: native GGUF (fastest) by default; ONNX
                # bundle when configured (prefer_onnx) or native unavailable.
                # (ONNX step graph is ~10-25x slower than native today due to
                # per-step KV state copies; kept for packaging portability.)
                samples = None
                sr = 24000
                prefer_onnx = bool(neutts_config.get('prefer_onnx', False))
                try:
                    from core import neutts_onnx_engine as _noe
                    if _noe.neutts_onnx_available() and (
                            prefer_onnx or not _ne.neutts_engine_ready()
                            or not _ne.neutts_models_ready()):
                        units = sentence.split()
                        samples, sr = _noe.synthesize_voice(
                            units, voice, seed=seed, language=language)
                        if not len(samples):
                            samples = None
                except Exception as exc:
                    logger.warning("NeuTTS ONNX synth failed (%s); falling back to native.", exc)
                    samples = None
                if samples is None:
                    if not _ne.neutts_engine_ready() or not _ne.neutts_models_ready():
                        logger.error(
                            "NeuTTS ONNX bundle missing and native engine unavailable. "
                            "Download from Settings > NeuTTS.")
                        return
                    samples, sr = _ne.synthesize(
                        sentence, voice, hf_token=hf_token, language=language, seed=seed,
                    )
                if not len(samples):
                    logger.warning("NeuTTS produced no audio for a sentence; skipping.")
                    continue
                if not played_any:
                    age = _consume_dictation_stop_age()
                    since = f" ({age:.2f}s since dictation stop)" if age is not None else ""
                    logger.info(f"NeuTTS Mini 1 first audio in {time.perf_counter() - t0:.2f}s{since}")
                    played_any = True
                _play_samples_float(samples, sr, device_index=device_index, label="NeuTTS Mini 1")
            except Exception as exc:
                if played_any:
                    logger.warning("NeuTTS sentence failed mid-playback (%s); continuing.", exc)
                else:
                    raise
        if played_any:
            logger.info(f"NeuTTS Mini 1 done in {time.perf_counter() - t0:.2f}s")
    except Exception as exc:
        logger.error("NeuTTS Mini 1 failure: %s", exc)
        _report_tts_error(f"NeuTTS Mini 1 failed: {exc}")


def test_neutts_voice(text: str, neutts_config: dict, device_index: int = None, on_done=None):
    """Test NeuTTS Mini 1 settings (Settings test button)."""
    def task():
        config = load_config()
        config.setdefault('tts_providers', {}).setdefault('NeuTTS Mini 1', {}).update(neutts_config)
        config['tts_providers']['NeuTTS Mini 1']['enabled'] = True
        _speak_neutts(text, config, device_index=device_index)
    _spawn_test_task(task, on_done)


def extract_quoted_text(text: str) -> str:
    match = re.search(r'"([^"]+)"|\'([^\']+)\'', text)
    if match:
        return match.group(1) or match.group(2)
    return text

# Symbols/digraphs mapped to spoken words before TTS. TTS engines tend to
# skip or garble these (and some used to crash cp1252 console logging).
_DIGRAPH_WORDS = [
    ("->", " to "), ("=>", " implies "), (">=", " greater than or equal to "),
    ("<=", " less than or equal to "), ("!=", " not equal to "), ("==", " equals "),
    ("&&", " and "), ("||", " or "),
]
_SYMBOL_WORDS = {
    # Arrows
    "\u2192": " to ", "\u27f6": " to ", "\u21d2": " implies ",
    "\u2190": " left arrow ", "\u2191": " up arrow ", "\u2193": " down arrow ",
    "\u2194": " left-right arrow ", "\u21d0": " left arrow ", "\u21d1": " up arrow ",
    "\u21d3": " down arrow ", "\u2197": " up-right arrow ", "\u2198": " down-right arrow ",
    "\u2199": " down-left arrow ", "\u2196": " up-left arrow ",
    # Math / logic
    "\u00d7": " times ", "\u00f7": " divided by ", "\u2264": " less than or equal to ",
    "\u2265": " greater than or equal to ", "\u2260": " not equal to ",
    "\u2248": " approximately ", "\u00b1": " plus or minus ", "\u221e": " infinity ",
    "\u221a": " square root of ", "\u03c0": " pi ", "\u00b0": " degrees ",
    "\u2211": " sum ", "\u220f": " product ", "\u222b": " integral ",
    "\u2208": " in ", "\u2209": " not in ", "\u2282": " subset of ", "\u2283": " superset of ",
    "\u2227": " and ", "\u2228": " or ", "\u00ac": " not ",
    # Currency / legal / misc symbols
    "\u20ac": " euro ", "\u00a3": " pound ", "\u00a5": " yen ", "\u00a2": " cent ",
    "\u00a9": " copyright ", "\u00ae": " registered ", "\u2122": " trademark ",
    "\u00a7": " section ", "\u00b6": " paragraph ",
    # Bullets, stars, checks, shapes
    "\u2022": " bullet ", "\u25aa": " bullet ", "\u25ab": " bullet ", "\u25e6": " bullet ",
    "\u2605": " star ", "\u2606": " star ", "\u2713": " checkmark ", "\u2714": " checkmark ",
    "\u2717": " cross ", "\u2718": " cross ", "\u2715": " times ",
    "\u25b6": " play ", "\u25c0": " back ", "\u25a0": " square ", "\u25a1": " square ",
    "\u25cf": " circle ", "\u25cb": " circle ", "\u25b2": " triangle ", "\u25bc": " triangle ",
    "\u25c6": " diamond ",
    # Punctuation normalization (to ASCII equivalents engines handle well)
    "\u2014": ", ", "\u2013": " - ", "\u2010": "-", "\u2011": "-",
    "\u2026": "...", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u00ab": '"', "\u00bb": '"', "\u2039": "'", "\u203a": "'",
    "\u00a0": " ", "\u2007": " ", "\u202f": " ",
    # ASCII symbols engines usually skip/garble when reading code or paths
    "\\": " backslash ", "_": " underscore ", "|": " pipe ", "~": " approximately ",
    "^": " to the power of ", "#": " hash ", "@": " at ", "`": " ",
    "\u200b": "", "\u200c": "", "\u200d": "", "\ufe0e": "", "\ufe0f": "",
}

def map_symbols_for_speech(text: str) -> str:
    """Map symbols/digraphs to spoken words; keep letters in any script.

    Non-ASCII letters (accented Latin, Japanese, Chinese, ...) are preserved
    for the multilingual engines; remaining symbols/emoji are dropped.
    Idempotent: the output is plain words/punctuation, safe to re-map.
    """
    if not text:
        return text
    for src, dst in _DIGRAPH_WORDS:
        text = text.replace(src, dst)
    out = []
    for ch in text:
        word = _SYMBOL_WORDS.get(ch)
        if word is not None:
            out.append(word)
        elif ord(ch) < 128:
            out.append(ch)
        elif unicodedata.category(ch)[0] in ("L", "M", "N", "P"):
            out.append(ch)
        else:
            out.append(" ")
    return re.sub(r"[ \t]{2,}", " ", "".join(out))

def speak_text(text: str, override_device_index: int = None):
    """Adds text to the TTS queue to be spoken."""
    if not text:
        return
    text = map_symbols_for_speech(text)
    if not text.strip():
        return
    # Pass the full selection to TTS (no quoted text extraction).
    # Bounded queue: if speech backs up, drop the oldest pending item
    # rather than blocking the caller (dictation thread) indefinitely.
    try:
        tts_queue.put_nowait((text, override_device_index))
    except queue.Full:
        try:
            tts_queue.get_nowait()
        except queue.Empty:
            pass
        try:
            tts_queue.put_nowait((text, override_device_index))
        except queue.Full:
            logger.warning("TTS queue full; dropping utterance.")

def _tts_worker():
    """The worker thread that processes the TTS queue."""
    while True:
        try:
            text, override_device_index = tts_queue.get()

            with tts_playback_lock:
                if tts_interrupt_event.is_set():
                    tts_interrupt_event.clear() # Clear for the next run
                    continue

                config = load_config()
                provider = config.get('active_tts_provider', 'Windows SAPI')
                provider_config = config.get('tts_providers', {}).get(provider, {})

                if not provider_config.get('enabled'):
                    logger.warning(f"TTS provider '{provider}' is disabled.")
                    continue

                device_index = override_device_index
                if device_index is None:
                    device_index = resolve_output_device_index(config)

                logger.info(f"Speaking via {provider} on device {device_index}: '{text[:50]}...'")

                engine_map = {
                    'Windows SAPI': _speak_sapi,
                    'OpenAI': _speak_openai,
                    'Kokoro TTS': _speak_kokoro,
                    'Piper TTS': _speak_piper,
                    'ZipVoice TTS': _speak_zipvoice,
                    'Pocket TTS': _speak_pocket,
                    'NeuTTS Mini 1': _speak_neutts
                }

                speak_function = engine_map.get(provider)
                if speak_function:
                    speak_function(text, config, device_index=device_index)
                else:
                    logger.error(f"Error: Unknown TTS provider '{provider}'.")

            tts_queue.task_done()

        except Exception as e:
            logger.error(f"Error in TTS worker thread: {e}")

# --- Start SAPI and TTS Worker Initialization ---
sapi_init_thread = threading.Thread(target=_sapi_worker, daemon=True)
sapi_init_thread.start()

tts_worker_thread = threading.Thread(target=_tts_worker, daemon=True)
tts_worker_thread.start()
