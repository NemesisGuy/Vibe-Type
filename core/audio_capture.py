# core/audio_capture.py

import pyaudio
import wave
import threading
import uuid
from datetime import datetime
import logging
import numpy as np
from core.config_manager import load_config

logger = logging.getLogger(__name__)

def get_input_devices():
    """Returns {\"<index>: <name>\": index} for every PyAudio input device.

    Mirrors core.tts.get_output_devices() so the settings UI can offer the
    same style of dropdown for the microphone. Returns a sentinel entry on
    failure/empty so callers always have something to display.
    """
    pa = pyaudio.PyAudio()
    devices = {}
    try:
        for i in range(pa.get_device_count()):
            dev_info = pa.get_device_info_by_index(i)
            if dev_info['maxInputChannels'] > 0:
                devices[f"{i}: {dev_info['name']}"] = i
    except Exception as e:
        logger.warning(f"Could not query audio input devices: {e}")
    finally:
        pa.terminate()
    return devices or {"No devices found": -1}

def get_input_device_details():
    """Returns [{index, name, hostapi}] for every PyAudio input device.

    Used to persist a device by (name, host API) so a reshuffled enumeration
    index does not silently switch the recording to a different microphone.
    """
    pa = pyaudio.PyAudio()
    details = []
    try:
        for i in range(pa.get_device_count()):
            dev_info = pa.get_device_info_by_index(i)
            if dev_info['maxInputChannels'] > 0:
                try:
                    hostapi = pa.get_host_api_info_by_index(dev_info['hostApi'])['name']
                except Exception:
                    hostapi = ""
                details.append({"index": i, "name": dev_info['name'], "hostapi": hostapi})
    except Exception as e:
        logger.warning(f"Could not query audio input device details: {e}")
    finally:
        pa.terminate()
    return details

def resolve_input_device_index(config):
    """Resolve the configured input device.

    Preference: (saved name + host API) -> saved name -> saved raw index.
    Indices are positional and reshuffle on plug/unplug; names are stable.
    """
    saved_name = config.get('input_device_name')
    saved_index = config.get('input_device_index')
    if saved_name:
        saved_hostapi = config.get('input_device_hostapi')
        try:
            details = get_input_device_details()
            for d in details:
                if d['name'] == saved_name and (not saved_hostapi or d['hostapi'] == saved_hostapi):
                    return d['index']
            for d in details:
                if d['name'] == saved_name:
                    return d['index']
            logger.warning(f"Saved input device {saved_name!r} not found; falling back to saved index {saved_index}")
        except Exception as e:
            logger.warning(f"Input device resolution by name failed ({e}); falling back to saved index")
    return saved_index

def test_input_device(device_index, duration=2.0, rate=16000, chunk_size=1024):
    """Record `duration` seconds from `device_index`; return (rms, peak) in 0..1.

    Raises whatever PyAudio raises on failure so the caller can report it.
    """
    audio = pyaudio.PyAudio()
    stream = None
    try:
        stream, actual_rate = _open_input_stream(audio, device_index, rate, chunk_size)
        chunks = []
        for _ in range(max(1, int(actual_rate / chunk_size * duration))):
            chunks.append(stream.read(chunk_size, exception_on_overflow=False))
        samples = np.frombuffer(b"".join(chunks), dtype=np.int16).astype(np.float32) / 32768.0
        if samples.size == 0:
            return 0.0, 0.0
        return float(np.sqrt(np.mean(samples ** 2))), float(np.max(np.abs(samples)))
    finally:
        if stream:
            stream.stop_stream()
            stream.close()
        audio.terminate()

def iter_input_levels(device_index, rate=16000, chunk_size=1024):
    """Yield (rms, peak) normalized to 0..1 per chunk from `device_index`.

    Opens the stream once and keeps it open, so callers (e.g. a live level
    meter) get a steady stream of levels without reopening the device.
    The stream is closed when the generator is exhausted/closed or raises.
    """
    audio = pyaudio.PyAudio()
    stream = None
    try:
        stream, _actual_rate = _open_input_stream(audio, device_index, rate, chunk_size)
        while True:
            data = stream.read(chunk_size, exception_on_overflow=False)
            samples = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            if samples.size == 0:
                yield 0.0, 0.0
            else:
                yield float(np.sqrt(np.mean(samples ** 2))), float(np.max(np.abs(samples)))
    finally:
        if stream:
            try:
                stream.stop_stream()
            except Exception:
                pass
            stream.close()
        audio.terminate()

# --- Globals ---
stop_recording_event = threading.Event()
recording_thread = None
current_recording_path = None
last_capture_ok = False

# --- Private Functions ---
def _open_input_stream(audio, device_index, rate, chunk_size):
    """Open an input stream, falling back to the device's native sample rate.

    Some devices (especially WASAPI entries) accept only their native rate
    and reject 16000 Hz with OSError -9997 ("Invalid sample rate").
    Returns (stream, actual_rate).
    """
    def _open(at_rate):
        return audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=at_rate,
            input=True,
            frames_per_buffer=chunk_size,
            input_device_index=device_index,
        )

    try:
        return _open(rate), rate
    except OSError:
        if device_index is None:
            raise
        native_rate = int(audio.get_device_info_by_index(device_index).get('defaultSampleRate', rate))
        if native_rate == rate:
            raise
        logger.info(f"Device {device_index} rejected {rate} Hz; retrying at native {native_rate} Hz.")
        return _open(native_rate), native_rate

def _get_audio_parameters():
    """Loads audio parameters from the config."""
    config = load_config()
    return {
        "format": pyaudio.paInt16,
        "channels": 1,
        "rate": 16000,
        "chunk_size": 1024,
        "device_index": resolve_input_device_index(config)
    }

def _record_audio_task(output_filename: str, stop_event: threading.Event):
    """The actual recording task, run in a separate thread."""
    global last_capture_ok
    params = _get_audio_parameters()
    audio = pyaudio.PyAudio()
    stream = None
    wave_file = None
    frames_written = 0
    success = False

    try:
        logger.info(f"Starting recording on device index: {params['device_index']}")
        stream, actual_rate = _open_input_stream(
            audio, params["device_index"], params["rate"], params["chunk_size"]
        )

        wave_file = wave.open(output_filename, 'wb')
        wave_file.setnchannels(params["channels"])
        wave_file.setsampwidth(audio.get_sample_size(params["format"]))
        wave_file.setframerate(actual_rate)

        logger.info("Recording started.")
        while not stop_event.is_set():
            data = stream.read(params["chunk_size"], exception_on_overflow=False)
            wave_file.writeframes(data)
            frames_written += len(data) // (2 * params["channels"])

        success = frames_written > 0
        logger.info("Recording stopped.")
    except Exception as e:
        logger.error(f"An error occurred during recording: {e}")
        success = False
    finally:
        if stream:
            try:
                stream.stop_stream()
            except Exception:
                pass
            stream.close()
        if audio:
            audio.terminate()
        if wave_file:
            wave_file.close()
        last_capture_ok = success
        if success:
            logger.info(f"Recording saved to {output_filename}")
        else:
            logger.warning(f"Recording failed; no usable audio written to {output_filename}")

# --- Public Functions ---
def start_capture(output_filename: str = None):
    """Starts the audio recording in a separate thread.

    With no filename, a unique per-session file is generated so overlapping
    sessions cannot overwrite each other's audio. Returns the output path,
    or None if a recording is already in progress.
    """
    global recording_thread, current_recording_path, last_capture_ok, stop_recording_event
    if recording_thread and recording_thread.is_alive():
        logger.warning("Recording is already in progress.")
        return None

    if not output_filename:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_filename = f"recording_{stamp}_{uuid.uuid4().hex[:8]}.wav"
    current_recording_path = output_filename
    last_capture_ok = False
    # Fresh event per session: a late-finishing thread from a previous
    # session can never be re-armed by clearing a shared event.
    stop_recording_event = threading.Event()
    recording_thread = threading.Thread(
        target=_record_audio_task, args=(output_filename, stop_recording_event), daemon=True
    )
    recording_thread.start()
    return output_filename

def stop_capture():
    """Stops the audio recording.

    Returns the recording path on success, or None if there is no usable
    recording (not recording, capture failed, or thread did not finish) —
    callers must not fall back to a stale file from a previous session.
    """
    global recording_thread
    if not (recording_thread and recording_thread.is_alive()):
        # Thread already finished (e.g. device open failed): success only
        # if it reported a completed capture.
        if last_capture_ok and current_recording_path:
            return current_recording_path
        logger.warning("No recording is currently in progress.")
        return None

    stop_recording_event.set()
    recording_thread.join(timeout=5.0) # Wait for the thread to finish
    if recording_thread.is_alive():
        logger.warning("Recording thread did not terminate cleanly.")
        return None
    if last_capture_ok and current_recording_path:
        return current_recording_path
    logger.warning("Recording did not complete successfully; discarding.")
    return None
