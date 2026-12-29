import json
import os
import pyaudio
from core.utils import get_config_path
import collections.abc
from core.encryption import encrypt, decrypt
import copy

from core.zipvoice_manager import DEFAULT_SAMPLE_NAME

# Define which fields in the config should be encrypted.
# The path is represented as a tuple of keys.
SENSITIVE_FIELDS = {
    ('ai_providers', 'Ollama', 'webhook_url'),
    ('tts_providers', 'OpenAI', 'api_key'),
    ('ai_providers', 'Cohere', 'api_key'),
    ('api', 'token'),
    ('tts_providers', 'Pocket TTS', 'hf_token'),
}

def _traverse_and_apply(config, func):
    """Traverses the config and applies the function to sensitive fields."""
    for path in SENSITIVE_FIELDS:
        current_level = config
        try:
            for i, key in enumerate(path):
                if i == len(path) - 1:
                    if key in current_level and current_level[key]:
                        current_level[key] = func(current_level[key])
                else:
                    current_level = current_level[key]
        except (KeyError, TypeError):
            # Path doesn't exist in this config, skip.
            continue

_default_input_device_cache = None

def get_default_input_device_index():
    """Gets the index of the default input device using PyAudio (cached).

    Cached because load_config() used to run this probe — constructing and
    terminating a PyAudio instance — on every single call.
    """
    global _default_input_device_cache
    if _default_input_device_cache is not None:
        return _default_input_device_cache
    pa = None
    try:
        pa = pyaudio.PyAudio()
        _default_input_device_cache = pa.get_default_input_device_info()['index']
    except Exception:
        print("Could not determine default input device.")
        _default_input_device_cache = 0 # Fallback if no default device is found
    finally:
        if pa is not None:
            pa.terminate()
    return _default_input_device_cache

def deep_update(d, u):
    """Recursively update a dictionary with values from another, creating keys if they don't exist.

    Type mismatches between user config and defaults (e.g. a dict where a
    scalar belongs) are skipped with a warning instead of crashing the load.
    """
    for k, v in u.items():
        if isinstance(v, collections.abc.Mapping):
            existing = d.get(k)
            if existing is not None and not isinstance(existing, collections.abc.Mapping):
                print(f"Warning: config key '{k}' has wrong type (expected scalar, got object); keeping default.")
                continue
            d[k] = deep_update(existing if isinstance(existing, dict) else {}, v)
        else:
            existing = d.get(k)
            if isinstance(existing, collections.abc.Mapping) and not isinstance(v, collections.abc.Mapping):
                print(f"Warning: config key '{k}' has wrong type (expected object, got scalar); keeping default.")
                continue
            d[k] = v
    return d

def load_config():
    """Loads configuration, applying defaults and decrypting sensitive fields."""
    config_path = get_config_path()
    defaults = {
        "hotkeys": {
            "toggle_dictation": ["<alt>+<caps_lock>"],
            "ai_dictation": ["<scroll_lock>"],
            "process_clipboard": ["<ctrl>+<alt>+p"],
            "explain_text": ["<alt>+<ctrl>+e"],
            "read_text": ["<alt>+<ctrl>+s"],
            "voice_conversation": ["<alt>+<ctrl>+t"],
            "summarize_text": ["<ctrl>+<alt>+z"],
            "correct_text": ["<ctrl>+<alt>+x"],
            "speak_from_clipboard": ["<ctrl>+<alt>+c"],
            "interrupt_speech": ["<ctrl>+<alt>+i"]
        },
        
        "active_ai_provider": "Ollama",
        "ai_providers": {
            "Ollama": {"enabled": True, "api_url": "http://localhost:11434", "model": "llama2", "webhook_url": ""},
            "Cohere": {"enabled": False, "api_key": "", "model": "command-r"}
        },
        
        "active_tts_provider": "Windows SAPI",
        "tts_providers": {
            "Windows SAPI": {"enabled": True, "voice_index": 0, "rate": 175},
            "OpenAI": {"enabled": False, "api_key": "", "model": "tts-1", "voice": "alloy"},
            "Kokoro TTS": {"enabled": False, "model_file": "kokoro-v1.0.int8.onnx", "voice": "am_adam"},
            "Piper TTS": {"enabled": False, "model": "en_US-lessac-medium.onnx"},
            "ZipVoice TTS": {
                "enabled": False,
                "backend": "torch",
                "model_name": "zipvoice",
                "sample_name": DEFAULT_SAMPLE_NAME,
                "speed": 1.0,
                "guidance_scale": None,
                "num_step": None,
                "target_rms": 0.1,
                "t_shift": 1.0,
                "remove_long_sil": False,
                "custom_prompt_wav": "",
                "custom_prompt_text_path": "",
                "custom_prompt_text": "",
                "model_dir": "",
                "torch_checkpoint": "",
                "torch_device": "",
                "vocoder_device": "cpu",
                "max_total_seconds": 25.0,
                "num_thread": 6,
                "onnx_int8": False
            },
            "Pocket TTS": {"enabled": False, "voice": "alba", "hf_token": "", "language": "en", "streaming": True},
            "NeuTTS Mini 1": {"enabled": False, "voice": "amelia", "hf_token": "", "language": "en", "seed": 0}
        },

        # Prompt texts live under ai_providers.Ollama.prompts (edited in
        # Settings); mode names must match core.ai's Chat/Explain/Summarize/Correct.
        "active_prompt": "Chat",
        
        "hardware": {
            "kokoro_execution_provider": "CPU",
            "piper_execution_provider": "CPU",
            "whisper_execution_provider": "CPU"
        },
        "history": {
            "transcript_limit": 100
        },
        "user_experience": {
            "show_status_overlay": True
        },
        "privacy": {
            "clipboard_privacy": False,
            "local_only_mode": False
        },

        "enable_text_injection": True,
        "language": "en",
        "audio": {
            "enhance_enabled": False,
            "whisper_vad": False,
            "whisper_vad_threshold": 0.5,
            "stt_engine": "whisper",
        },
        # Resolved lazily after merging (see below) so load_config() does not
        # spin up PyAudio when the user config already specifies a device.
        "input_device_index": None,
        "theme": "System",
        "whisper_model": "base",
        # New default API section so auto-start has predictable settings
        "api": {
            "enabled": True,
            "auto_start": False,
            "port": 9031,
            "host": "127.0.0.1",
            "token": ""
        },
        "mcp": {
            "auto_start": False,
            "port": 9032,
            "host": "127.0.0.1"
        }
    }
    
    config = defaults.copy()
    try:
        with open(config_path, 'r') as f:
            user_config = json.load(f)
            # Decrypt before merging
            _traverse_and_apply(user_config, decrypt)
            deep_update(config, user_config)

    except (FileNotFoundError, json.JSONDecodeError):
        pass
        
    # Ensure all hotkeys are lists for backward compatibility
    for action, hotkey in config.get("hotkeys", {}).items():
        if isinstance(hotkey, str):
            config["hotkeys"][action] = [hotkey]

    # Resolve the default input device only when the user config didn't specify one
    if config.get('input_device_index') is None and not config.get('input_device_name'):
        config['input_device_index'] = get_default_input_device_index()

    # Migrate legacy tray AI-mode names to the real prompt keys core reads.
    _legacy_modes = {"Assistant": "Chat", "Corrector": "Correct", "Summarizer": "Summarize"}
    if config.get('active_prompt') in _legacy_modes:
        config['active_prompt'] = _legacy_modes[config['active_prompt']]

    return config

def save_config(config):
    """Saves the configuration, encrypting sensitive fields before writing.

    Writes to a temp file in the same directory and atomically replaces the
    target, so a crash mid-save can never truncate the user's config.
    """
    config_path = get_config_path()

    # Create a deep copy to avoid encrypting the live config object
    config_to_save = copy.deepcopy(config)

    # Encrypt sensitive fields before saving
    _traverse_and_apply(config_to_save, encrypt)

    tmp_path = config_path + ".tmp"
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(config_to_save, f, indent=4)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, config_path)

def get_mcp_auto_start(config):
    return config.get('mcp', {}).get('auto_start', False)

def set_mcp_auto_start(config, value):
    if 'mcp' not in config:
        config['mcp'] = {}
    config['mcp']['auto_start'] = value
    return config
