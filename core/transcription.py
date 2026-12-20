# core/transcription.py
import subprocess
import os
import logging
from core.utils import get_resource_path, get_config_path

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """Raised when transcription cannot be performed.

    Callers must handle this explicitly instead of string-matching
    "error" in a returned transcript (which discards real speech
    containing the word 'error').
    """


def _find_executable(directory: str) -> str | None:
    """Searches for a whisper executable in the given directory."""
    for exe_name in ["whisper-cli.exe", "whisper.exe", "main.exe"]:
        exe_path = os.path.join(directory, exe_name)
        if os.path.exists(exe_path):
            logger.info(f"Found executable: {exe_path}")
            return exe_path
    return None

def transcribe_audio(audio_file_path: str) -> str:
    """
    Transcribes an audio file using the whisper.cpp executable and returns the text.
    Raises TranscriptionError on any failure; an empty return means no speech found.
    """
    logger.info(f"Attempting to transcribe audio file: {audio_file_path}")

    config = _load_config()

    # Optional Parakeet engine (speech.cpp): much faster than whisper-small
    # on this hardware in our 2026-12-20 eval; falls back to Whisper when
    # the model/binary are missing so dictation never hard-fails on it.
    if config.get('stt_engine') == 'parakeet':
        parakeet_text = _transcribe_parakeet(audio_file_path)
        if parakeet_text is not None:
            return parakeet_text
        logger.warning("Parakeet unavailable; falling back to Whisper.")
    model_name = config.get('whisper_model', 'base')
    execution_provider = config.get('whisper_execution_provider', 'CPU')
    language = config.get('language', 'en')

    # --- Path Setup ---
    whisper_dir = get_resource_path("bin/whisper_new")
    whisper_executable = _find_executable(whisper_dir)

    if not whisper_executable:
        raise TranscriptionError(f"Could not find whisper-cli.exe, whisper.exe, or main.exe in '{whisper_dir}'")

    model_path = get_resource_path(os.path.join("models", "whisper", f"ggml-{model_name}.bin"))
    absolute_audio_path = os.path.abspath(audio_file_path)
    output_file_path = os.path.join(os.path.dirname(absolute_audio_path), "transcription_output")

    # --- Pre-flight Checks ---
    if not os.path.exists(model_path):
        raise TranscriptionError(f"Model file not found at {model_path}")
    if not os.path.exists(absolute_audio_path):
        raise TranscriptionError(f"Audio file not found at {absolute_audio_path}")

    # --- Command Execution ---
    command = [
        whisper_executable,
        "-m", model_path,
        "-f", absolute_audio_path,
        "-l", language,
        "-otxt",
        "-of", output_file_path
    ]

    if config.get('whisper_vad'):
        vad_model = get_resource_path(os.path.join("models", "whisper", "ggml-silero-v5.1.2.bin"))
        if os.path.exists(vad_model):
            command += ["--vad", "-vm", vad_model]
            vad_threshold = config.get('whisper_vad_threshold')
            if vad_threshold is not None:
                try:
                    command += ["-vt", str(float(vad_threshold))]
                except (TypeError, ValueError):
                    pass
        else:
            logger.warning(f"Whisper VAD enabled but model not found at {vad_model}; transcribing without VAD.")

    temp_inc = config.get('whisper_temp_inc')
    if temp_inc is not None:
        try:
            command += ["-tpi", str(float(temp_inc))]
        except (TypeError, ValueError):
            pass

    beam_size = config.get('whisper_beam_size')
    if beam_size:
        command += ["-bs", str(int(beam_size))]
    threads = config.get('whisper_threads')
    if threads:
        command += ["-t", str(int(threads))]

    # This whisper-cli build uses the GPU by default (when built with GPU
    # support) and rejects a --gpu flag, so GPU needs no argument; CPU must
    # opt out with --no-gpu.
    if str(execution_provider).upper() == "CPU":
        command.append("--no-gpu")

    try:
        logger.info(f"Executing Whisper from directory: {whisper_dir}")
        subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       check=True, timeout=180, cwd=whisper_dir, startupinfo=_get_startup_info())
    except subprocess.CalledProcessError as e:
        error_msg = f"Whisper failed with exit code {e.returncode}.\nStderr: {(e.stderr or '').strip()[:500]}"
        logger.error(error_msg)
        raise TranscriptionError(error_msg) from e
    except subprocess.TimeoutExpired as e:
        logger.error("Whisper timed out after 180s")
        raise TranscriptionError("Whisper transcription timed out after 180s") from e
    except FileNotFoundError as e:
        raise TranscriptionError(f"Could not run whisper executable '{whisper_executable}': {e}") from e

    transcript_filepath = output_file_path + ".txt"
    if not os.path.exists(transcript_filepath):
        # Some builds exit 0 after printing usage (e.g. bad flags) without
        # producing output; treat that as an error, not an empty transcript.
        raise TranscriptionError("Whisper produced no output file (did it run correctly? Check whisper-cli flags for this build).")

    try:
        with open(transcript_filepath, 'r', encoding='utf-8') as f:
            transcribed_text = f.read().strip()
    finally:
        try:
            os.remove(transcript_filepath)
        except OSError:
            pass

    logger.info("Transcription successful.")
    return transcribed_text

def _load_config():
    config_path = get_config_path()
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            import json
            config = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        config = {}
    return {
        "whisper_model": config.get("whisper_model", "base"),
        "whisper_execution_provider": config.get("hardware", {}).get("whisper_execution_provider", "CPU"),
        "language": config.get("language", "en"),
        "whisper_beam_size": config.get("whisper_beam_size"),
        "whisper_threads": config.get("whisper_threads"),
        "whisper_vad": config.get("audio", {}).get("whisper_vad", False),
        "whisper_vad_threshold": config.get("audio", {}).get("whisper_vad_threshold"),
        "whisper_temp_inc": config.get("whisper_temp_inc"),
        "stt_engine": config.get("audio", {}).get("stt_engine", "whisper"),
    }


_PARAKEET_MODEL = os.path.join("models", "asr", "parakeet-tdt-0.6B-v3-Q8_0.gguf")
_PARAKEET_EXE = os.path.join("bin", "speech_cpp", "speech.exe")


def _transcribe_parakeet(audio_file_path: str):
    """Transcribe via speech.cpp Parakeet. Returns text, or None to fall back to Whisper."""
    exe = get_resource_path(_PARAKEET_EXE)
    model = get_resource_path(_PARAKEET_MODEL)
    if not (os.path.exists(exe) and os.path.exists(model)):
        logger.warning(f"Parakeet not available (exe={exe}, model={model})")
        return None
    absolute_audio_path = os.path.abspath(audio_file_path)
    if not os.path.exists(absolute_audio_path):
        raise TranscriptionError(f"Audio file not found at {absolute_audio_path}")
    command = [exe, "asr", model, absolute_audio_path]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180, cwd=os.path.dirname(exe),
        )
    except subprocess.TimeoutExpired as e:
        raise TranscriptionError("Parakeet transcription timed out after 180s") from e
    except FileNotFoundError as e:
        logger.warning(f"Parakeet executable could not run ({e}); falling back to Whisper")
        return None
    if result.returncode != 0:
        raise TranscriptionError(
            f"Parakeet failed with exit code {result.returncode}: {(result.stderr or '').strip()[:500]}"
        )
    return (result.stdout or "").strip()

def _get_startup_info():
    if os.name == 'nt':
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        return startupinfo
    return None
