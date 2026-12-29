# gui/settings_window.py

import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser
import os
import json
import requests
import threading
from pathlib import Path

# Import from core
from core.config_manager import load_config, save_config, get_default_input_device_index
from core.audio_capture import get_input_devices, test_input_device, get_input_device_details
from gui.mic_level import MicLevelMeter
from gui.settings_helpers import add_linked_entry as _add_linked_entry
from gui.settings_tabs import build_api_tab, build_mcp_tab, build_hardware_tab, build_pocket_tab, build_neutts_tab
from core.app_state import (
    register_mcp_log_callback,
    start_mcp,
    stop_mcp,
    restart_mcp,
    is_mcp_running,
    set_mcp_auto_start,
    get_mcp_log_history,
    clear_mcp_log_history,
)
from core.tts import (
    get_available_sapi_voices, get_kokoro_voices, get_output_devices,
    available_sapi_voices_cache, sapi_initialization_event,
    get_output_device_details, get_default_output_device_index,
    play_test_sound, speak_text, trigger_kokoro_model_download,
    open_benchmark_folder, get_kokoro_models, trigger_kokoro_benchmark,
    test_kokoro_voice, get_piper_model_files, get_voices_for_piper_model,
    test_sapi_voice, test_piper_voice, test_openai_voice, get_kokoro_languages,
    test_zipvoice_voice, get_zipvoice_samples
)
from core.ai import test_ollama_connection, send_webhook_test, get_ai_response, get_ollama_models
from core.model_manager import delete_piper_model, import_piper_models
from core.transcript_saver import clear_transcript_history, open_transcript_history_folder
from core.analytics import load_analytics_data, reset_analytics_data
from core.performance_monitor import get_performance_metrics
from core.api_manager import start_api_server, stop_api_server, restart_api_server, is_api_running
from core.zipvoice_manager import open_zipvoice_samples_folder

def create_settings_window(parent: tk.Tk, on_save_callback=None, on_restart_callback=None, open_tab=None):
    config = load_config()
    window = tk.Toplevel(parent)
    window.title("VibeType Settings")
    # Fit the window to the screen so the Save/Cancel bar can never land
    # off-screen on smaller displays (content-requested height can exceed it).
    try:
        _sw = window.winfo_screenwidth()
        _sh = window.winfo_screenheight()
        _w = min(1280, max(900, _sw - 80))
        _h = min(860, max(620, _sh - 100))
        window.geometry(f"{_w}x{_h}")
        window.minsize(900, 600)
    except Exception:
        pass
    window.grab_set()

    # --- Style and Theme Setup (sv_ttk modern theme, legacy fallback) ---
    style = ttk.Style(window)
    theme = config.get("theme", "System")

    def _system_is_dark():
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as _k:
                _v, _ = winreg.QueryValueEx(_k, "AppsUseLightTheme")
                return _v == 0
        except Exception:
            return True

    _effective_theme = theme
    if _effective_theme == "System":
        _effective_theme = "Dark" if _system_is_dark() else "Light"
    _is_dark = _effective_theme == "Dark"
    theme_bg = "#2b2b2b" if _is_dark else "#f0f0f0"
    theme_fg = "#ffffff" if _is_dark else "#000000"
    entry_bg = "#3c3c3c" if _is_dark else "#ffffff"
    try:
        import sv_ttk
        sv_ttk.set_theme("dark" if _is_dark else "light")
        # Plain-tk widget palette must match the sv_ttk surface, not ttk lookups
        # (sv_ttk leaves TFrame backgrounds empty, which rendered a light window).
        theme_bg = "#1c1c1c" if _is_dark else "#f0f0f0"
        theme_fg = "#ffffff" if _is_dark else "#000000"
        entry_bg = "#2b2b2b" if _is_dark else "#ffffff"
        style.configure("TCheckbutton", background=theme_bg, foreground=theme_fg,
                        indicatorbackground=entry_bg, selectcolor=entry_bg)
        style.configure("TRadiobutton", background=theme_bg, foreground=theme_fg)
        # sv_ttk leaves frame/notebook surfaces transparent (inheriting the
        # light window default); pin them to the theme surface color.
        style.configure("TFrame", background=theme_bg)
        style.configure("TNotebook", background=theme_bg)
        style.configure("TLabel", background=theme_bg, foreground=theme_fg)
        style.configure("TLabelFrame", background=theme_bg, foreground=theme_fg)
        style.configure("TLabelFrame.Label", background=theme_bg, foreground=theme_fg)
        style.configure("TLabelframe", background=theme_bg, foreground=theme_fg)
        style.configure("TLabelframe.Label", background=theme_bg, foreground=theme_fg)
        style.configure("Conflict.TEntry", foreground="#000000", fieldbackground="#ffcccc")
        window.configure(background=theme_bg)
    except Exception as e:
        print(f"sv_ttk theme failed ({e}); falling back to legacy ttk styling.")
        try:
            style.theme_use('vista' if os.name == 'nt' else 'default')
            style_map = {
                '.': {'background': theme_bg, 'foreground': theme_fg},
                'TFrame': {'background': theme_bg},
                'TLabel': {'background': theme_bg, 'foreground': theme_fg},
                'TLabelFrame': {'background': theme_bg, 'foreground': theme_fg},
                'TLabelFrame.Label': {'background': theme_bg, 'foreground': theme_fg},
                'TCheckbutton': {'background': theme_bg, 'foreground': theme_fg, 'indicatorbackground': entry_bg, 'selectcolor': entry_bg},
                'TRadiobutton': {'background': theme_bg, 'foreground': theme_fg},
                'TNotebook': {'background': theme_bg},
                'TNotebook.Tab': {'background': theme_bg, 'foreground': theme_fg},
                'TScrollbar': {'background': theme_bg, 'troughcolor': entry_bg},
                'TEntry': {'fieldbackground': entry_bg, 'foreground': theme_fg, 'insertcolor': theme_fg},
                'TButton': {'foreground': theme_fg, 'background': "#555555" if _is_dark else "#f0f0f0"},
            }
            for widget_style, options in style_map.items():
                style.configure(widget_style, **options)
            style.map("TNotebook.Tab", background=[("selected", entry_bg)], foreground=[("selected", theme_fg)])
            style.configure("Conflict.TEntry", foreground="#000000", fieldbackground="#ffcccc")
            window.configure(background=theme_bg)
        except tk.TclError:
            window.configure(background=theme_bg)

    # --- Data and Maps ---
    # Lazy: device enumeration + SAPI voice cache populate on first visit
    # to their tabs (see _lazy_* handlers below) instead of blocking window
    # construction on PyAudio init / SAPI thread waits.
    output_devices = {}
    if sapi_initialization_event.is_set():
        sapi_voices = list(available_sapi_voices_cache)
    else:
        sapi_voices = []
    sapi_voice_map = {desc: index for desc, index in sapi_voices}
    sapi_index_map = {index: desc for desc, index in sapi_voices}
    output_device_map = {name: index for name, index in output_devices.items()}
    output_index_map = {index: name for name, index in output_devices.items()}
    input_devices = {}
    input_device_map = {name: index for name, index in input_devices.items()}
    input_index_map = {index: name for name, index in input_devices.items()}

    # Mark the system-default devices in both dropdowns (display only;
    # save handlers strip the marker back off the stored device name).
    def _mark_default(mapping, default_index):
        if default_index is None:
            return mapping
        return {(k + " (default)" if v == default_index else k): v for k, v in mapping.items()}

    try:
        output_device_map = _mark_default(output_device_map, get_default_output_device_index())
        output_index_map = {index: name for name, index in output_device_map.items()}
    except Exception:
        pass
    try:
        input_device_map = _mark_default(input_device_map, get_default_input_device_index())
        input_index_map = {index: name for name, index in input_device_map.items()}
    except Exception:
        pass

    # --- Helper Functions (defined early to avoid NameError) ---
    def get_selected_device_index():
        return output_device_map.get(speaker_desc_var.get())

    def get_selected_input_device_index():
        return input_device_map.get(mic_desc_var.get())

    # --- Variables ---
    theme_var = tk.StringVar(window, value=config.get('theme', 'System'))
    enable_text_injection_var = tk.BooleanVar(window, value=config.get('enable_text_injection'))
    
    api_config = config.get('api', {})
    api_enabled_var = tk.BooleanVar(window, value=api_config.get('enabled', True))
    api_auto_start_var = tk.BooleanVar(window, value=api_config.get('auto_start', False))
    api_port_var = tk.StringVar(window, value=str(api_config.get('port', 9031)))
    api_host_var = tk.StringVar(window, value=api_config.get('host', '127.0.0.1'))
    api_token_var = tk.StringVar(window, value=api_config.get('token', ''))

    active_ai_provider_var = tk.StringVar(window, value=config.get('active_ai_provider', 'Ollama'))
    _cohere_cfg_init = config.get('ai_providers', {}).get('Cohere', {})
    cohere_enabled_var = tk.BooleanVar(window, value=_cohere_cfg_init.get('enabled', False))
    cohere_api_key_var = tk.StringVar(window, value=_cohere_cfg_init.get('api_key', ''))
    cohere_model_var = tk.StringVar(window, value=_cohere_cfg_init.get('model', 'command-r'))

    ollama_config = config.get('ai_providers', {}).get('Ollama', {})
    ollama_enabled_var = tk.BooleanVar(window, value=ollama_config.get('enabled', False))
    ollama_url_var = tk.StringVar(window, value=ollama_config.get('api_url', ''))
    ollama_model_var = tk.StringVar(window, value=ollama_config.get('model', ''))
    ai_speak_response_var = tk.BooleanVar(window, value=ollama_config.get('speak_response', True))
    use_thinking_fillers_var = tk.BooleanVar(window, value=ollama_config.get('use_thinking_fillers', False))
    webhook_enabled_var = tk.BooleanVar(window, value=ollama_config.get('webhook_enabled', False))
    webhook_url_var = tk.StringVar(window, value=ollama_config.get('webhook_url', ''))

    active_tts_provider_var = tk.StringVar(window, value=config.get('active_tts_provider'))
    
    sapi_config = config.get('tts_providers', {}).get('Windows SAPI', {})
    initial_sapi_voice_desc = sapi_index_map.get(sapi_config.get('voice_index', 0))
    sapi_enabled_var = tk.BooleanVar(window, value=sapi_config.get('enabled', True))
    sapi_voice_desc_var = tk.StringVar(window, value=initial_sapi_voice_desc)
    sapi_rate_var = tk.IntVar(window, value=sapi_config.get('rate', 0))
    sapi_volume_var = tk.IntVar(window, value=sapi_config.get('volume', 100))

    openai_config = config.get('tts_providers', {}).get('OpenAI', {})
    openai_enabled_var = tk.BooleanVar(window, value=openai_config.get('enabled', False))
    openai_api_key_var = tk.StringVar(window, value=openai_config.get('api_key', ''))
    openai_voice_var = tk.StringVar(window, value=openai_config.get('voice', 'alloy'))
    openai_speed_var = tk.DoubleVar(window, value=openai_config.get('speed', 1.0))

    kokoro_config = config.get('tts_providers', {}).get('Kokoro TTS', {})
    kokoro_enabled_var = tk.BooleanVar(window, value=kokoro_config.get('enabled', False))
    kokoro_model_file_var = tk.StringVar(window, value=kokoro_config.get('model_file'))
    kokoro_language_var = tk.StringVar(window, value=kokoro_config.get('language', 'English (US)'))
    kokoro_voice_var = tk.StringVar(window, value=kokoro_config.get('voice'))
    kokoro_enable_blending_var = tk.BooleanVar(window, value=kokoro_config.get('enable_voice_blending', False))
    kokoro_voice_2_var = tk.StringVar(window, value=kokoro_config.get('voice_2'))
    kokoro_voice_3_var = tk.StringVar(window, value=kokoro_config.get('voice_3'))
    kokoro_voice_4_var = tk.StringVar(window, value=kokoro_config.get('voice_4'))
    kokoro_voice_5_var = tk.StringVar(window, value=kokoro_config.get('voice_5'))
    kokoro_enable_voice_2_var = tk.BooleanVar(window, value=kokoro_config.get('enable_voice_2', False))
    kokoro_enable_voice_3_var = tk.BooleanVar(window, value=kokoro_config.get('enable_voice_3', False))
    kokoro_enable_voice_4_var = tk.BooleanVar(window, value=kokoro_config.get('enable_voice_4', False))
    kokoro_enable_voice_5_var = tk.BooleanVar(window, value=kokoro_config.get('enable_voice_5', False))
    kokoro_voice_weight_1_var = tk.DoubleVar(window, value=kokoro_config.get('voice_weight_1', 1.0))
    kokoro_voice_weight_2_var = tk.DoubleVar(window, value=kokoro_config.get('voice_weight_2', 1.0))
    kokoro_voice_weight_3_var = tk.DoubleVar(window, value=kokoro_config.get('voice_weight_3', 1.0))
    kokoro_voice_weight_4_var = tk.DoubleVar(window, value=kokoro_config.get('voice_weight_4', 1.0))
    kokoro_voice_weight_5_var = tk.DoubleVar(window, value=kokoro_config.get('voice_weight_5', 1.0))

    piper_config = config.get('tts_providers', {}).get('Piper TTS', {})
    piper_enabled_var = tk.BooleanVar(window, value=piper_config.get('enabled', False))
    piper_model_file_var = tk.StringVar(window, value=piper_config.get('model'))
    piper_voice_var = tk.StringVar(window, value=piper_config.get('voice'))
    piper_length_scale_var = tk.DoubleVar(window, value=piper_config.get('length_scale', 1.0))

    zipvoice_config = config.get('tts_providers', {}).get('ZipVoice TTS', {})
    zipvoice_samples = get_zipvoice_samples()
    zipvoice_samples_map = {sample.name: sample for sample in zipvoice_samples}
    zipvoice_display_to_name = {sample.display_name: sample.name for sample in zipvoice_samples}
    zipvoice_name_to_display = {sample.name: sample.display_name for sample in zipvoice_samples}

    default_zipvoice_sample = zipvoice_config.get('sample_name')
    if not default_zipvoice_sample or default_zipvoice_sample not in zipvoice_samples_map:
        default_zipvoice_sample = zipvoice_samples[0].name if zipvoice_samples else ""

    try:
        zipvoice_speed_value = float(zipvoice_config.get('speed', 1.0) or 1.0)
    except (TypeError, ValueError):
        zipvoice_speed_value = 1.0

    zipvoice_enabled_var = tk.BooleanVar(window, value=zipvoice_config.get('enabled', False))
    _pocket_cfg_init = config.get('tts_providers', {}).get('Pocket TTS', {})
    pocket_enabled_var = tk.BooleanVar(window, value=_pocket_cfg_init.get('enabled', False))
    pocket_voice_var = tk.StringVar(window, value=_pocket_cfg_init.get('voice', 'alba'))
    pocket_hf_token_var = tk.StringVar(window, value=_pocket_cfg_init.get('hf_token', ''))
    pocket_streaming_var = tk.BooleanVar(window, value=_pocket_cfg_init.get('streaming', True))
    _neutts_cfg_init = config.get('tts_providers', {}).get('NeuTTS Mini 1', {})
    neutts_enabled_var = tk.BooleanVar(window, value=_neutts_cfg_init.get('enabled', False))
    neutts_voice_var = tk.StringVar(window, value=_neutts_cfg_init.get('voice', 'amelia'))
    neutts_hf_token_var = tk.StringVar(window, value=_neutts_cfg_init.get('hf_token', ''))
    neutts_language_var = tk.StringVar(window, value=_neutts_cfg_init.get('language', 'en'))
    zipvoice_sample_var = tk.StringVar(window, value=default_zipvoice_sample)
    zipvoice_sample_display_var = tk.StringVar(
        window,
        value=zipvoice_name_to_display.get(default_zipvoice_sample, "No samples found" if not zipvoice_samples else zipvoice_samples[0].display_name)
    )
    zipvoice_model_var = tk.StringVar(window, value=zipvoice_config.get('model_name', 'zipvoice'))
    zipvoice_backend_var = tk.StringVar(window, value=(zipvoice_config.get('backend') or 'torch').lower())
    zipvoice_speed_var = tk.DoubleVar(window, value=zipvoice_speed_value)
    zipvoice_prompt_preview_var = tk.StringVar(window, value="")

    hardware_config = config.get('hardware', {})
    kokoro_execution_provider_var = tk.StringVar(window, value=hardware_config.get('kokoro_execution_provider', 'CPU'))
    piper_execution_provider_var = tk.StringVar(window, value=hardware_config.get('piper_execution_provider', 'CPU'))
    whisper_execution_provider_var = tk.StringVar(window, value=hardware_config.get('whisper_execution_provider', 'CPU'))
    whisper_model_var = tk.StringVar(window, value=config.get('whisper_model', 'base'))
    whisper_language_var = tk.StringVar(window, value=config.get('language', 'en'))
    whisper_vad_var = tk.BooleanVar(window, value=config.get('audio', {}).get('whisper_vad', False))
    whisper_vad_threshold_var = tk.StringVar(window, value=str(config.get('audio', {}).get('whisper_vad_threshold', 0.5)))
    whisper_temp_inc_var = tk.StringVar(window, value=str(config.get('whisper_temp_inc')) if config.get('whisper_temp_inc') is not None else '')
    stt_engine_var = tk.StringVar(window, value=config.get('audio', {}).get('stt_engine', 'whisper'))

    audio_config = config.get('audio', {})
    initial_output_device_desc = output_index_map.get(audio_config.get('output_device_index'))
    if initial_output_device_desc is None and audio_config.get('output_device_name'):
        for _desc in output_device_map:
            _raw_name = _desc.split(': ', 1)[1] if ': ' in _desc else _desc
            if _raw_name == audio_config['output_device_name']:
                initial_output_device_desc = _desc
                break
    if initial_output_device_desc is None:
        initial_output_device_desc = output_index_map.get(get_default_output_device_index())
    speaker_desc_var = tk.StringVar(window, value=initial_output_device_desc)
    # Mic selection is the top-level input_device_index read by core.audio_capture.
    # Fall back to the system default mic if the saved index no longer exists
    # (device indices shift when devices are plugged/unplugged).
    initial_input_device_desc = input_index_map.get(config.get('input_device_index'))
    if initial_input_device_desc is None:
        initial_input_device_desc = input_index_map.get(get_default_input_device_index())
    mic_desc_var = tk.StringVar(window, value=initial_input_device_desc)
    # Live mic level meter (off by default; toggled in the Audio I/O tab).
    mic_level_enabled_var = tk.BooleanVar(window, value=False)
    mic_level_text_var = tk.StringVar(window, value="Level meter off")
    mic_level_meter = None  # replaced with MicLevelMeter in the Audio I/O tab section
    speak_transcription_var = tk.BooleanVar(window, value=audio_config.get('speak_transcription_result', True))
    enhance_enabled_var = tk.BooleanVar(window, value=audio_config.get('enhance_enabled', False))

    # --- TTS provider radio sync ---
    # Each provider tab's checkbox used to be an independent "Enable" gate,
    # so several could be on while speech always used the Audio I/O
    # dropdown's Active Provider (usually Kokoro). Now checking a provider
    # activates it (and unchecks the rest); the dropdown mirrors the same var.
    _tts_enable_vars = {
        'Windows SAPI': sapi_enabled_var,
        'OpenAI': openai_enabled_var,
        'Kokoro TTS': kokoro_enabled_var,
        'Piper TTS': piper_enabled_var,
        'ZipVoice TTS': zipvoice_enabled_var,
        'Pocket TTS': pocket_enabled_var,
        'NeuTTS Mini 1': neutts_enabled_var,
    }
    _tts_switching = [False]

    def _tts_provider_activated(provider):
        if _tts_switching[0]:
            return
        _tts_switching[0] = True
        try:
            active_tts_provider_var.set(provider)
            for _name, _var in _tts_enable_vars.items():
                _var.set(_name == provider)
        finally:
            _tts_switching[0] = False

    def _make_tts_radio(provider, var):
        def _cb(*_a):
            if var.get():
                _tts_provider_activated(provider)
        var.trace_add('write', _cb)

    for _provider_name, _provider_var in _tts_enable_vars.items():
        _make_tts_radio(_provider_name, _provider_var)

    def _on_active_provider_changed(*_a):
        if _tts_switching[0]:
            return
        _p = active_tts_provider_var.get()
        if _p in _tts_enable_vars:
            _tts_switching[0] = True
            try:
                for _name, _var in _tts_enable_vars.items():
                    _var.set(_name == _p)
            finally:
                _tts_switching[0] = False

    active_tts_provider_var.trace_add('write', _on_active_provider_changed)
    _init_provider = active_tts_provider_var.get()
    if _init_provider in _tts_enable_vars:
        _tts_provider_activated(_init_provider)

    history_config = config.get('history', {})
    transcript_limit_var = tk.StringVar(window, value=str(history_config.get('transcript_limit', 100)))
    hotkeys_vars = {action: [tk.StringVar(window, value=hk) for hk in hotkeys] for action, hotkeys in config.get('hotkeys', {}).items()}

    user_experience_config = config.get('user_experience', {})
    show_status_overlay_var = tk.BooleanVar(window, value=user_experience_config.get('show_status_overlay', True))

    privacy_config = config.get('privacy', {})
    clipboard_privacy_var = tk.BooleanVar(window, value=privacy_config.get('clipboard_privacy', False))
    local_only_mode_var = tk.BooleanVar(window, value=privacy_config.get('local_only_mode', False))
    enable_hotkeys_var = tk.BooleanVar(window, value=privacy_config.get('enable_hotkeys', True))
    enable_microphone_var = tk.BooleanVar(window, value=privacy_config.get('enable_microphone', True))

    # --- UI Layout ---
    main_frame = ttk.Frame(window, padding="10")
    main_frame.pack(expand=True, fill="both")
    notebook = ttk.Notebook(main_frame)
    notebook.pack(expand=True, fill="both")

    # --- Tabs ---
    tabs = {name: ttk.Frame(notebook, padding="10") for name in ["General", "Hotkeys", "AI", "Audio I/O", "Windows SAPI", "OpenAI TTS", "Kokoro TTS", "Piper TTS", "ZipVoice TTS", "Pocket TTS", "NeuTTS Mini 1", "Hardware", "Models", "Security & Privacy", "Analytics", "API", "MCP", "About"]}
    for name, tab_frame in tabs.items():
        notebook.add(tab_frame, text=name)

    # --- General Tab ---
    ux_frame = ttk.LabelFrame(tabs["General"], text="User Experience", padding="10")
    ux_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    ttk.Checkbutton(ux_frame, text="Show Status Overlay", variable=show_status_overlay_var).pack(anchor="w")
    ttk.Checkbutton(ux_frame, text="Enable Automatic Text Injection", variable=enable_text_injection_var).pack(anchor="w")

    appearance_frame = ttk.LabelFrame(tabs["General"], text="Appearance", padding="10")
    appearance_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    appearance_frame.columnconfigure(1, weight=1)
    ttk.Label(appearance_frame, text="Theme:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(appearance_frame, theme_var, theme_var.get(), "System", "Light", "Dark").grid(row=0, column=1, sticky="ew", padx=5)

    history_frame = ttk.LabelFrame(tabs["General"], text="History & Cache", padding="10")
    history_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
    history_frame.columnconfigure(1, weight=1)
    ttk.Label(history_frame, text="Transcript History Limit (0 for unlimited):").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(history_frame, textvariable=transcript_limit_var, width=10).grid(row=0, column=1, sticky="w", padx=5)
    
    history_buttons_frame = ttk.Frame(history_frame)
    history_buttons_frame.grid(row=1, column=0, columnspan=2, pady=5, sticky='w')
    ttk.Button(history_buttons_frame, text="View History", command=open_transcript_history_folder).pack(side="left", padx=5)
    ttk.Button(history_buttons_frame, text="Clear Transcript History", command=clear_transcript_history).pack(side="left", padx=5)

    # --- Hotkeys Tab ---
    hotkey_canvas = tk.Canvas(tabs["Hotkeys"], bg=theme_bg, highlightthickness=0)
    hotkey_scrollbar = ttk.Scrollbar(tabs["Hotkeys"], orient="vertical", command=hotkey_canvas.yview)
    hotkey_scrollable_frame = ttk.Frame(hotkey_canvas)
    hotkey_scrollable_frame.bind("<Configure>", lambda e: hotkey_canvas.configure(scrollregion=hotkey_canvas.bbox("all")))
    hotkey_canvas.create_window((0, 0), window=hotkey_scrollable_frame, anchor="nw")
    hotkey_canvas.configure(yscrollcommand=hotkey_scrollbar.set)
    hotkey_canvas.pack(side="left", fill="both", expand=True)
    hotkey_scrollbar.pack(side="right", fill="y")

    # Configure grid columns for horizontal wrapping
    max_columns = 3
    for i in range(max_columns):
        hotkey_scrollable_frame.columnconfigure(i, weight=1)
    
    action_frames, all_hotkey_entries = {}, []
    def check_for_conflicts():
        all_hotkeys = [entry.get() for entry in all_hotkey_entries if entry.get()]
        conflicts = {hk for hk in all_hotkeys if all_hotkeys.count(hk) > 1}
        for entry in all_hotkey_entries:
            entry.configure(style="Conflict.TEntry" if entry.get() in conflicts else "TEntry")

    def _redraw_action_frame(action):
        frame = action_frames[action]
        for widget in frame.winfo_children():
            widget.destroy()
        
        hotkey_vars_list = hotkeys_vars[action]
        for j, hotkey_var in enumerate(hotkey_vars_list):
            entry = ttk.Entry(frame, textvariable=hotkey_var)
            entry.grid(row=j, column=0, sticky="ew", padx=5, pady=2)
            entry.bind("<KeyRelease>", lambda e: check_for_conflicts())
            all_hotkey_entries.append(entry)
            remove_button = ttk.Button(frame, text="-", width=2, command=lambda a=action, v=hotkey_var: remove_hotkey(a, v))
            remove_button.grid(row=j, column=1, padx=5)
        add_button = ttk.Button(frame, text="+", width=2, command=lambda a=action: add_hotkey(a))
        add_button.grid(row=len(hotkey_vars_list), column=1, padx=5)
        check_for_conflicts()

    def add_hotkey(action):
        hotkeys_vars[action].append(tk.StringVar(window))
        _redraw_action_frame(action)

    def remove_hotkey(action, var_to_remove):
        hotkeys_vars[action].remove(var_to_remove)
        all_hotkey_entries[:] = [e for e in all_hotkey_entries if e.getvar(e['textvariable']) != var_to_remove.get()]
        _redraw_action_frame(action)

    # Grid layout for hotkey action frames
    row, col = 0, 0
    for action, hotkeys in hotkeys_vars.items():
        action_frame = ttk.LabelFrame(hotkey_scrollable_frame, text=action.replace('_', ' ').title(), padding="10")
        action_frame.grid(row=row, column=col, sticky="nsew", padx=5, pady=5)
        action_frame.columnconfigure(0, weight=1)
        action_frames[action] = action_frame
        _redraw_action_frame(action)
        
        col += 1
        if col >= max_columns:
            col = 0
            row += 1
            
    check_for_conflicts()

    # --- AI Tab ---
    ollama_frame = ttk.LabelFrame(tabs["AI"], text="AI Processing (Ollama)", padding="10")
    ollama_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    ollama_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(ollama_frame, text="Enable Ollama AI Processing", variable=ollama_enabled_var).grid(row=0, column=0, columnspan=3, sticky="w", padx=5)
    ttk.Label(ollama_frame, text="API URL:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(ollama_frame, textvariable=ollama_url_var).grid(row=1, column=1, columnspan=2, sticky="ew", padx=5)
    
    ttk.Label(ollama_frame, text="Model Name:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    model_frame = ttk.Frame(ollama_frame)
    model_frame.grid(row=2, column=1, columnspan=2, sticky="ew")
    model_frame.columnconfigure(0, weight=1)
    ollama_model_menu = ttk.OptionMenu(model_frame, ollama_model_var, ollama_model_var.get() or "Select a model")
    ollama_model_menu.grid(row=0, column=0, sticky="ew", padx=5)

    def refresh_ollama_models(quiet=False):
        api_url = ollama_url_var.get()
        models = get_ollama_models(api_url, quiet=quiet)
        menu = ollama_model_menu["menu"]
        menu.delete(0, "end")
        if models:
            for model in models:
                menu.add_command(label=model, command=lambda value=model: ollama_model_var.set(value))
            if not ollama_model_var.get() or ollama_model_var.get() not in models:
                ollama_model_var.set(models[0])
        # On failure/empty: keep whatever model was already configured.
        # Never overwrite a good saved value with a placeholder literal.

    refresh_button = ttk.Button(model_frame, text="Refresh", command=lambda: refresh_ollama_models())
    refresh_button.grid(row=0, column=1, padx=(0, 5))
    # Initial population deferred to first AI tab visit (network call).

    _ollama_lazy_loaded = [False]
    def _lazy_ollama_init(*_args):
        if _ollama_lazy_loaded[0]:
            return
        try:
            if notebook.tab(notebook.select(), "text") != "AI":
                return
        except Exception:
            return
        _ollama_lazy_loaded[0] = True
        refresh_ollama_models(quiet=True)

    notebook.bind("<<NotebookTabChanged>>", _lazy_ollama_init, add="+")

    test_button = ttk.Button(ollama_frame, text="Test Connection", command=lambda: test_ollama_connection(ollama_url_var.get()))
    test_button.grid(row=3, column=0, columnspan=3, pady=5)

    # Add thinking fillers checkbox
    ttk.Checkbutton(ollama_frame, text="Use thinking fillers (speaks phrases while AI processes)", variable=use_thinking_fillers_var).grid(row=4, column=0, columnspan=3, sticky="w", padx=5, pady=2)

    provider_frame = ttk.LabelFrame(tabs["AI"], text="AI Provider", padding="10")
    provider_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    provider_frame.columnconfigure(1, weight=1)
    ttk.Label(provider_frame, text="Active Provider:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(provider_frame, active_ai_provider_var, active_ai_provider_var.get() or "Ollama", "Ollama", "Cohere").grid(row=0, column=1, sticky="ew", padx=5)

    cohere_frame = ttk.LabelFrame(tabs["AI"], text="Cohere (remote API)", padding="10")
    cohere_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
    cohere_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(cohere_frame, text="Enable Cohere", variable=cohere_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)
    ttk.Label(cohere_frame, text="API Key:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(cohere_frame, textvariable=cohere_api_key_var, show="*").grid(row=1, column=1, sticky="ew", padx=5)
    ttk.Label(cohere_frame, text="Model:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(cohere_frame, textvariable=cohere_model_var).grid(row=2, column=1, sticky="ew", padx=5)

    ai_modes_frame = ttk.LabelFrame(tabs["AI"], text="AI Modes", padding="10")
    ai_modes_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=5)
    ai_modes_frame.columnconfigure(0, weight=1)

    ai_notebook = ttk.Notebook(ai_modes_frame)
    ai_notebook.pack(expand=True, fill="both", pady=5, padx=5)

    ai_mode_tabs = {}
    ai_prompt_entries = {}
    default_prompts = {
        "Summarize": "Summarize the following text, focusing on the key points and main ideas. Be concise and clear. Be concise , your response will be spoken via TTS exactly as you reply",
        "Explain": "Be concise, you are a helpful ai voice assistant , your response will be spoken via TTS exactly as you reply Explain the following text in simple and easy-to-understand terms. Use analogies or examples if helpful. Be concise , your response will be spoken via TTS exactly as you reply",
        "Correct": "Correct any grammatical errors, spelling mistakes, or typos in the following text. Preserve the original meaning. Be concise , your response will be spoken via TTS exactly as you reply",
        "Chat": "You are a helpful AI assistant. Respond to the user's query in a conversational and informative manner. Be concise , your response will be spoken via TTS exactly as you reply",
    }
    for mode in ["Summarize", "Explain", "Correct", "Chat"]:
        tab = ttk.Frame(ai_notebook, padding="10")
        ai_notebook.add(tab, text=mode)
        ai_mode_tabs[mode] = tab

        prompt_label = ttk.Label(tab, text=f"System Prompt for {mode} Mode:")
        prompt_label.pack(anchor="w")

        prompt_text = tk.Text(tab, height=8, width=60, wrap=tk.WORD, relief=tk.SOLID, borderwidth=1, bg=entry_bg, fg=theme_fg, insertbackground=theme_fg)
        prompt_text.pack(expand=True, fill="both", pady=(5,0))
        ai_prompt_entries[mode] = prompt_text

    for mode, text_widget in ai_prompt_entries.items():
        prompt = config.get('ai_providers', {}).get('Ollama', {}).get('prompts', {}).get(mode, default_prompts.get(mode, ''))
        text_widget.insert("1.0", prompt)

    ai_output_frame = ttk.LabelFrame(tabs["AI"], text="AI Output", padding="10")
    ai_output_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=5)
    ai_output_frame.columnconfigure(0, weight=1)
    ttk.Checkbutton(ai_output_frame, text="Automatically speak AI responses", variable=ai_speak_response_var).pack(anchor="w")

    output_hooks_frame = ttk.LabelFrame(tabs["AI"], text="Output Hooks (Webhook)", padding="10")
    output_hooks_frame.grid(row=5, column=0, columnspan=2, sticky="ew", pady=5)
    output_hooks_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(output_hooks_frame, text="Enable Webhook", variable=webhook_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)
    ttk.Label(output_hooks_frame, text="Webhook URL:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(output_hooks_frame, textvariable=webhook_url_var).grid(row=1, column=1, sticky="ew", padx=5)
    ttk.Button(output_hooks_frame, text="Send Test Payload", command=lambda: send_webhook_test(webhook_url_var.get())).grid(row=2, column=0, columnspan=2, pady=5)

    # --- Security & Privacy Tab ---
    privacy_frame = ttk.LabelFrame(tabs["Security & Privacy"], text="Clipboard Settings", padding="10")
    privacy_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    privacy_frame.columnconfigure(0, weight=1)
    ttk.Checkbutton(privacy_frame, text="Disable clipboard read/write (dictation still copies transcript)", variable=clipboard_privacy_var).pack(anchor="w")

    network_frame = ttk.LabelFrame(tabs["Security & Privacy"], text="Network Settings", padding="10")
    network_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    network_frame.columnconfigure(0, weight=1)
    ttk.Checkbutton(network_frame, text="Enable Local-Only Mode (disables all network requests)", variable=local_only_mode_var).pack(anchor="w")

    permissions_frame = ttk.LabelFrame(tabs["Security & Privacy"], text="Permission Controls", padding="10")
    permissions_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
    permissions_frame.columnconfigure(0, weight=1)
    ttk.Checkbutton(permissions_frame, text="Enable Global Hotkeys", variable=enable_hotkeys_var).pack(anchor="w")
    ttk.Checkbutton(permissions_frame, text="Enable Microphone Access", variable=enable_microphone_var).pack(anchor="w")

    # --- Analytics Tab ---
    analytics_container = ttk.Frame(tabs["Analytics"], padding="10")
    analytics_container.pack(fill="both", expand=True)

    stats_frame = ttk.LabelFrame(analytics_container, text="Usage Statistics", padding="10")
    stats_frame.pack(fill="x", expand=True, pady=5)

    analytics_tree = ttk.Treeview(stats_frame, columns=("Category", "Item", "Count"), show="headings")
    analytics_tree.heading("Category", text="Category")
    analytics_tree.heading("Item", text="Item")
    analytics_tree.heading("Count", text="Count")
    analytics_tree.pack(fill="both", expand=True, pady=5)

    def populate_analytics_tree():
        for i in analytics_tree.get_children():
            analytics_tree.delete(i)
        data = load_analytics_data()
        for category, items in data.items():
            for item, count in items.items():
                analytics_tree.insert("", "end", values=(category, item, count))

    def handle_reset_analytics():
        if messagebox.askyesno("Reset Analytics", "Are you sure you want to reset all usage statistics?"):
            reset_analytics_data()
            populate_analytics_tree()

    # Create a frame for the buttons
    analytics_buttons_frame = ttk.Frame(stats_frame)
    analytics_buttons_frame.pack(fill="x", pady=5)

    refresh_button = ttk.Button(analytics_buttons_frame, text="Refresh", command=populate_analytics_tree)
    refresh_button.pack(side="left", padx=5)

    reset_button = ttk.Button(analytics_buttons_frame, text="Reset Statistics", command=handle_reset_analytics)
    reset_button.pack(side="left", padx=5)

    populate_analytics_tree() # Initial population

    perf_frame = ttk.LabelFrame(analytics_container, text="Performance Dashboard", padding="10")
    perf_frame.pack(fill="x", expand=True, pady=5)

    cpu_label = ttk.Label(perf_frame, text="CPU Usage:")
    cpu_label.grid(row=0, column=0, sticky="w", padx=5, pady=2)
    cpu_value = ttk.Label(perf_frame, text="N/A")
    cpu_value.grid(row=0, column=1, sticky="w", padx=5)

    ram_label = ttk.Label(perf_frame, text="RAM Usage:")
    ram_label.grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ram_value = ttk.Label(perf_frame, text="N/A")
    ram_value.grid(row=1, column=1, sticky="w", padx=5)

    gpu_label = ttk.Label(perf_frame, text="GPU Usage:")
    gpu_label.grid(row=2, column=0, sticky="w", padx=5, pady=2)
    gpu_value = ttk.Label(perf_frame, text="N/A")
    gpu_value.grid(row=2, column=1, sticky="w", padx=5)

    _update_perf_job = None
    def update_performance_labels():
        try:
            metrics = get_performance_metrics()
            cpu_value.config(text=metrics['cpu_usage'])
            ram_value.config(text=metrics['ram_usage'])
            gpu_value.config(text=metrics['gpu_usage'])
            global _update_perf_job
            _update_perf_job = window.after(2000, update_performance_labels) # Update every 2 seconds
        except tk.TclError: # Window was destroyed
            pass

    def on_destroy(event):
        if event.widget == window:
            if _update_perf_job:
                window.after_cancel(_update_perf_job)

    window.bind("<Destroy>", on_destroy)
    update_performance_labels()

    def _busy_button(btn):
        """Disable a Test button with Testing... label; return a restore callback."""
        orig_text = btn.cget("text")
        btn.configure(state="disabled", text="Testing...")
        def restore():
            window.after(0, lambda: btn.configure(state="normal", text=orig_text))
        return restore

    # --- SAPI Tab ---
    sapi_frame = ttk.LabelFrame(tabs["Windows SAPI"], text="Windows SAPI Settings", padding="10")
    sapi_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    sapi_frame.columnconfigure(1, weight=1)
    ttk.Label(sapi_frame, text="Voice:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    sapi_voice_menu = ttk.OptionMenu(sapi_frame, sapi_voice_desc_var, initial_sapi_voice_desc or "Select a voice", *(sapi_voice_map.keys()))
    sapi_voice_menu.grid(row=0, column=1, sticky="ew", padx=5)
    
    ttk.Label(sapi_frame, text="Rate (-10 to 10):").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Scale(sapi_frame, from_=-10, to=10, orient='horizontal', variable=sapi_rate_var).grid(row=1, column=1, sticky="ew", padx=5)

    ttk.Label(sapi_frame, text="Volume (0 to 100):").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.Scale(sapi_frame, from_=0, to=100, orient='horizontal', variable=sapi_volume_var).grid(row=2, column=1, sticky="ew", padx=5)
    ttk.Checkbutton(sapi_frame, text="Use as active TTS engine", variable=sapi_enabled_var).grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=2)

    sapi_test_frame = ttk.LabelFrame(tabs["Windows SAPI"], text="Test SAPI Voice", padding="10")
    sapi_test_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    sapi_test_frame.columnconfigure(0, weight=1)
    sapi_test_text_var = tk.StringVar(window, value="This is a test of the Windows SAPI voice.")
    ttk.Entry(sapi_test_frame, textvariable=sapi_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    def run_sapi_test():
        voice_index = sapi_voice_map.get(sapi_voice_desc_var.get())
        if voice_index is None:
            messagebox.showwarning("No SAPI Voice Selected", "Please select a SAPI voice first.", parent=window)
            return
        test_sapi_voice(sapi_test_text_var.get(), voice_index, int(sapi_rate_var.get()), int(sapi_volume_var.get()),
                        on_done=_busy_button(sapi_test_button))

    sapi_test_button = ttk.Button(sapi_test_frame, text="Test Voice", command=run_sapi_test)
    sapi_test_button.grid(row=0, column=1, padx=5, pady=5)

    _sapi_lazy_loaded = [False]
    def _lazy_sapi_init(*_args):
        nonlocal sapi_voice_map, sapi_index_map
        if _sapi_lazy_loaded[0]:
            return
        try:
            if notebook.tab(notebook.select(), "text") != "Windows SAPI":
                return
        except Exception:
            return
        _sapi_lazy_loaded[0] = True
        voices = get_available_sapi_voices()
        sapi_voice_map = {desc: index for desc, index in voices}
        sapi_index_map = {index: desc for desc, index in voices}
        menu = sapi_voice_menu["menu"]
        menu.delete(0, "end")
        for desc in sapi_voice_map:
            menu.add_command(label=desc, command=lambda v=desc: sapi_voice_desc_var.set(v))
        if sapi_voice_desc_var.get() not in sapi_voice_map:
            _desc = sapi_index_map.get(sapi_config.get('voice_index', 0))
            if _desc:
                sapi_voice_desc_var.set(_desc)

    notebook.bind("<<NotebookTabChanged>>", _lazy_sapi_init, add="+")

    # --- OpenAI TTS Tab ---
    openai_main_frame = ttk.LabelFrame(tabs["OpenAI TTS"], text="OpenAI TTS Settings", padding="10")
    openai_main_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    openai_main_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(openai_main_frame, text="Use as active TTS engine", variable=openai_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)
    ttk.Label(openai_main_frame, text="API Key:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(openai_main_frame, textvariable=openai_api_key_var, show="*").grid(row=1, column=1, sticky="ew", padx=5)
    ttk.Label(openai_main_frame, text="Voice:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(openai_main_frame, openai_voice_var, openai_voice_var.get(), "alloy", "echo", "fable", "onyx", "nova", "shimmer").grid(row=2, column=1, sticky="ew", padx=5)
    ttk.Label(openai_main_frame, text="Speed (0.25x - 4.0x):").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    ttk.Scale(openai_main_frame, from_=0.25, to=4.0, orient='horizontal', variable=openai_speed_var).grid(row=3, column=1, sticky="ew", padx=5)

    openai_test_frame = ttk.LabelFrame(tabs["OpenAI TTS"], text="Test OpenAI Voice", padding="10")
    openai_test_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    openai_test_frame.columnconfigure(0, weight=1)
    openai_test_text_var = tk.StringVar(window, value="This is a test of the OpenAI text to speech system.")
    ttk.Entry(openai_test_frame, textvariable=openai_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    def run_openai_test():
        if not openai_api_key_var.get().strip():
            messagebox.showwarning("No OpenAI API Key", "Enter an OpenAI API key first (saved keys are encrypted in config).", parent=window)
            return
        test_openai_voice(openai_test_text_var.get(), openai_voice_var.get(), openai_api_key_var.get(), openai_speed_var.get(), device_index=get_selected_device_index(), model=openai_config.get('model', 'tts-1'),
                          on_done=_busy_button(openai_test_button))

    openai_test_button = ttk.Button(openai_test_frame, text="Test Voice", command=run_openai_test)
    openai_test_button.grid(row=0, column=1, padx=5, pady=5)

    # --- Kokoro TTS Tab ---
    kokoro_main_frame = ttk.LabelFrame(tabs["Kokoro TTS"], text="Kokoro TTS Settings", padding="10")
    kokoro_main_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    kokoro_main_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(kokoro_main_frame, text="Use as active TTS engine", variable=kokoro_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)
    ttk.Label(kokoro_main_frame, text="Model File:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    # Lazy: model/language/voice lists populate on first Kokoro tab visit
    # (get_kokoro_* initializes the ONNX engine, which blocked window creation).
    kokoro_model_menu = ttk.OptionMenu(kokoro_main_frame, kokoro_model_file_var, kokoro_model_file_var.get() or "Select a model")
    kokoro_model_menu.grid(row=1, column=1, sticky="ew", padx=5)

    ttk.Label(kokoro_main_frame, text="Language:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    kokoro_lang_menu = ttk.OptionMenu(kokoro_main_frame, kokoro_language_var, kokoro_language_var.get() or "Select a language")
    kokoro_lang_menu.grid(row=2, column=1, sticky="ew", padx=5)

    ttk.Label(kokoro_main_frame, text="Voice:").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    kokoro_voice_menu = ttk.OptionMenu(kokoro_main_frame, kokoro_voice_var, kokoro_voice_var.get() or "Select a voice")
    kokoro_voice_menu.grid(row=3, column=1, sticky="ew", padx=5)

    def update_kokoro_voices_menu(*args):
        selected_language = kokoro_language_var.get()
        voices = get_kokoro_voices(selected_language)
        current_voice = kokoro_voice_var.get()
        menu = kokoro_voice_menu["menu"]
        menu.delete(0, "end")

        if voices:
            for voice in voices:
                menu.add_command(label=voice, command=lambda v=voice: kokoro_voice_var.set(v))
            # Preserve the configured voice when still valid; only default
            # to the first voice when there is no usable current selection.
            kokoro_voice_var.set(current_voice if current_voice in voices else voices[0])
            kokoro_voice_menu.configure(state="normal")
        else:
            # Leave the var empty (save guards prevent persisting a placeholder).
            kokoro_voice_var.set("")
            kokoro_voice_menu.configure(state="disabled")

    kokoro_language_var.trace_add("write", update_kokoro_voices_menu)
    # Initial population deferred to first Kokoro tab visit (see lazy init below).

    # --- Voice Mixer ---
    mixer_frame = ttk.LabelFrame(tabs["Kokoro TTS"], text="Voice Mixer", padding="10")
    mixer_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=5)
    mixer_frame.columnconfigure(1, weight=1)
    mixer_frame.columnconfigure(2, weight=1)
    mixer_frame.columnconfigure(3, weight=0)

    ttk.Checkbutton(mixer_frame, text="Enable Voice Blending", variable=kokoro_enable_blending_var).grid(row=0, column=0, columnspan=4, sticky="w", padx=5)

    # Voice 1 (Primary)
    ttk.Label(mixer_frame, text="Primary Voice:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Scale(mixer_frame, from_=0, to=1, orient='horizontal', variable=kokoro_voice_weight_1_var).grid(row=1, column=1, columnspan=2, sticky="ew", padx=5)
    _add_linked_entry(mixer_frame, kokoro_voice_weight_1_var, 1, 3)

    # Voice 2
    ttk.Checkbutton(mixer_frame, text="", variable=kokoro_enable_voice_2_var).grid(row=2, column=0, sticky="w", padx=5)
    kokoro_voice_2_menu = ttk.OptionMenu(mixer_frame, kokoro_voice_2_var, kokoro_voice_2_var.get() or "Select a voice")
    kokoro_voice_2_menu.grid(row=2, column=1, sticky="ew", padx=5)
    ttk.Scale(mixer_frame, from_=0, to=1, orient='horizontal', variable=kokoro_voice_weight_2_var).grid(row=2, column=2, sticky="ew", padx=5)
    _add_linked_entry(mixer_frame, kokoro_voice_weight_2_var, 2, 3)

    # Voice 3
    ttk.Checkbutton(mixer_frame, text="", variable=kokoro_enable_voice_3_var).grid(row=3, column=0, sticky="w", padx=5)
    kokoro_voice_3_menu = ttk.OptionMenu(mixer_frame, kokoro_voice_3_var, kokoro_voice_3_var.get() or "Select a voice")
    kokoro_voice_3_menu.grid(row=3, column=1, sticky="ew", padx=5)
    ttk.Scale(mixer_frame, from_=0, to=1, orient='horizontal', variable=kokoro_voice_weight_3_var).grid(row=3, column=2, sticky="ew", padx=5)
    _add_linked_entry(mixer_frame, kokoro_voice_weight_3_var, 3, 3)

    # Voice 4
    ttk.Checkbutton(mixer_frame, text="", variable=kokoro_enable_voice_4_var).grid(row=4, column=0, sticky="w", padx=5)
    kokoro_voice_4_menu = ttk.OptionMenu(mixer_frame, kokoro_voice_4_var, kokoro_voice_4_var.get() or "Select a voice")
    kokoro_voice_4_menu.grid(row=4, column=1, sticky="ew", padx=5)
    ttk.Scale(mixer_frame, from_=0, to=1, orient='horizontal', variable=kokoro_voice_weight_4_var).grid(row=4, column=2, sticky="ew", padx=5)
    _add_linked_entry(mixer_frame, kokoro_voice_weight_4_var, 4, 3)

    # Voice 5
    ttk.Checkbutton(mixer_frame, text="", variable=kokoro_enable_voice_5_var).grid(row=5, column=0, sticky="w", padx=5)
    kokoro_voice_5_menu = ttk.OptionMenu(mixer_frame, kokoro_voice_5_var, kokoro_voice_5_var.get() or "Select a voice")
    kokoro_voice_5_menu.grid(row=5, column=1, sticky="ew", padx=5)
    ttk.Scale(mixer_frame, from_=0, to=1, orient='horizontal', variable=kokoro_voice_weight_5_var).grid(row=5, column=2, sticky="ew", padx=5)
    _add_linked_entry(mixer_frame, kokoro_voice_weight_5_var, 5, 3)

    def update_mixer_voices_menu(*args):
        selected_language = kokoro_language_var.get()
        voices = get_kokoro_voices(selected_language)
        for menu_var, menu in [(kokoro_voice_2_var, kokoro_voice_2_menu), (kokoro_voice_3_var, kokoro_voice_3_menu), (kokoro_voice_4_var, kokoro_voice_4_menu), (kokoro_voice_5_var, kokoro_voice_5_menu)]:
            current_voice = menu_var.get()
            menu["menu"].delete(0, "end")
            if voices:
                for voice in voices:
                    menu["menu"].add_command(label=voice, command=lambda v=voice, m=menu_var: m.set(v))
                if current_voice in voices:
                    menu_var.set(current_voice)
                else:
                    menu_var.set(voices[0])
                menu.configure(state="normal")
            else:
                menu_var.set("")
                menu.configure(state="disabled")

    kokoro_language_var.trace_add("write", update_mixer_voices_menu)

    # --- Lazy Kokoro population on first tab visit ---
    _kokoro_lazy_loaded = [False]
    def _lazy_kokoro_init(*_args):
        if _kokoro_lazy_loaded[0]:
            return
        try:
            if notebook.tab(notebook.select(), "text") != "Kokoro TTS":
                return
        except Exception:
            return
        _kokoro_lazy_loaded[0] = True
        try:
            models = get_kokoro_models()
            menu = kokoro_model_menu["menu"]
            menu.delete(0, "end")
            for model_name in models:
                menu.add_command(label=model_name, command=lambda v=model_name: kokoro_model_file_var.set(v))
            if not kokoro_model_file_var.get() and models:
                kokoro_model_file_var.set(models[0])
        except Exception as e:
            print(f"Kokoro model list failed to load: {e}")
        try:
            languages = get_kokoro_languages()
            menu = kokoro_lang_menu["menu"]
            menu.delete(0, "end")
            for lang in languages:
                menu.add_command(label=lang, command=lambda v=lang: kokoro_language_var.set(v))
        except Exception as e:
            print(f"Kokoro language list failed to load: {e}")
        update_kokoro_voices_menu()
        update_mixer_voices_menu()

    notebook.bind("<<NotebookTabChanged>>", _lazy_kokoro_init)

    def run_kokoro_test():
        test_config = {
            'enable_voice_blending': kokoro_enable_blending_var.get(),
            'voice': kokoro_voice_var.get(),
            'voice_weight_1': kokoro_voice_weight_1_var.get(),
            'enable_voice_2': kokoro_enable_voice_2_var.get(),
            'voice_2': kokoro_voice_2_var.get(),
            'voice_weight_2': kokoro_voice_weight_2_var.get(),
            'enable_voice_3': kokoro_enable_voice_3_var.get(),
            'voice_3': kokoro_voice_3_var.get(),
            'voice_weight_3': kokoro_voice_weight_3_var.get(),
            'enable_voice_4': kokoro_enable_voice_4_var.get(),
            'voice_4': kokoro_voice_4_var.get(),
            'voice_weight_4': kokoro_voice_weight_4_var.get(),
            'enable_voice_5': kokoro_enable_voice_5_var.get(),
            'voice_5': kokoro_voice_5_var.get(),
            'voice_weight_5': kokoro_voice_weight_5_var.get(),
            'language': kokoro_language_var.get()
        }
        test_kokoro_voice(
            kokoro_test_text_var.get(),
            kokoro_config=test_config,
            device_index=get_selected_device_index(),
            on_done=_busy_button(kokoro_test_button)
        )

    kokoro_test_frame = ttk.LabelFrame(tabs["Kokoro TTS"], text="Test Kokoro Voice", padding="10")
    kokoro_test_frame.grid(row=6, column=0, columnspan=2, sticky="ew", pady=5)
    kokoro_test_frame.columnconfigure(0, weight=1)
    kokoro_test_text_var = tk.StringVar(window, value="中国人民不信邪也不怕邪")
    ttk.Entry(kokoro_test_frame, textvariable=kokoro_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    kokoro_test_button = ttk.Button(kokoro_test_frame, text="Test Voice", command=run_kokoro_test)
    kokoro_test_button.grid(row=0, column=1, padx=5, pady=5)

    kokoro_actions_frame = ttk.LabelFrame(tabs["Kokoro TTS"], text="Actions", padding="10")
    kokoro_actions_frame.grid(row=7, column=0, columnspan=2, sticky="ew", pady=5)
    kokoro_actions_frame.columnconfigure(0, weight=1)
    kokoro_actions_frame.columnconfigure(1, weight=1)
    kokoro_actions_frame.columnconfigure(2, weight=1)
    ttk.Button(kokoro_actions_frame, text="Download Models", command=trigger_kokoro_model_download).grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    ttk.Button(kokoro_actions_frame, text="View Benchmarks", command=open_benchmark_folder).grid(row=0, column=1, sticky="ew", padx=5, pady=5)
    ttk.Button(kokoro_actions_frame, text="Run Benchmark", command=trigger_kokoro_benchmark).grid(row=0, column=2, sticky="ew", padx=5, pady=5)

    # --- Piper TTS Tab ---
    piper_main_frame = ttk.LabelFrame(tabs["Piper TTS"], text="Piper TTS Settings", padding="10")
    piper_main_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    piper_main_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(piper_main_frame, text="Use as active TTS engine", variable=piper_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)
    
    # Create a frame for the model dropdown and its refresh button
    piper_model_frame = ttk.Frame(piper_main_frame)
    piper_model_frame.grid(row=1, column=1, sticky="ew", padx=5)
    piper_model_frame.columnconfigure(0, weight=1)

    piper_model_menu = ttk.OptionMenu(piper_model_frame, piper_model_file_var, piper_model_file_var.get() or "Select a model")
    piper_model_menu.grid(row=0, column=0, sticky="ew")

    def refresh_piper_model_dropdown():
        """Refreshes the Piper model dropdown menu."""
        models = get_piper_model_files()
        menu = piper_model_menu["menu"]
        menu.delete(0, "end")
        for model in models:
            menu.add_command(label=model, command=lambda value=model: piper_model_file_var.set(value))
        if not piper_model_file_var.get() and models:
            piper_model_file_var.set(models[0])

    # Initial population deferred to first Piper tab visit (lazy, like Kokoro).

    piper_model_refresh_button = ttk.Button(piper_model_frame, text="Refresh", command=refresh_piper_model_dropdown)
    piper_model_refresh_button.grid(row=0, column=1, padx=(5, 0))

    ttk.Label(piper_main_frame, text="Model File:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Label(piper_main_frame, text="Voice:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    piper_voice_menu = ttk.OptionMenu(piper_main_frame, piper_voice_var, "Select a voice")
    piper_voice_menu.grid(row=2, column=1, sticky="ew", padx=5)
    piper_voice_menu.configure(state="disabled")

    def update_piper_voices_menu(*args):
        selected_model = piper_model_file_var.get()
        voices = get_voices_for_piper_model(selected_model)
        current_voice = piper_voice_var.get()
        menu = piper_voice_menu["menu"]
        menu.delete(0, "end")

        if voices:
            for voice in voices:
                menu.add_command(label=voice, command=lambda v=voice: piper_voice_var.set(v))
            piper_voice_var.set(current_voice if current_voice in voices else voices[0])
            piper_voice_menu.configure(state="normal")
        else:
            piper_voice_var.set("")
            piper_voice_menu.configure(state="disabled")

    piper_model_file_var.trace_add("write", update_piper_voices_menu)

    # --- Lazy Piper population on first tab visit ---
    _piper_lazy_loaded = [False]
    def _lazy_piper_init(*_args):
        if _piper_lazy_loaded[0]:
            return
        try:
            if notebook.tab(notebook.select(), "text") != "Piper TTS":
                return
        except Exception:
            return
        _piper_lazy_loaded[0] = True
        refresh_piper_model_dropdown()
        if piper_model_file_var.get():
            update_piper_voices_menu()

    notebook.bind("<<NotebookTabChanged>>", _lazy_piper_init, add="+")

    ttk.Label(piper_main_frame, text="Speed (slower to faster):").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    ttk.Scale(piper_main_frame, from_=2.0, to=0.5, orient='horizontal', variable=piper_length_scale_var).grid(row=3, column=1, sticky="ew", padx=5)

    piper_test_frame = ttk.LabelFrame(tabs["Piper TTS"], text="Test Piper Voice", padding="10")
    piper_test_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    piper_test_frame.columnconfigure(0, weight=1)
    piper_test_text_var = tk.StringVar(window, value="This is a test of the Piper text to speech system.")
    ttk.Entry(piper_test_frame, textvariable=piper_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)

    def run_piper_test():
        model = piper_model_file_var.get()
        voice = piper_voice_var.get()
        if voice == "N/A (single voice model)" or not voice:
            voice = None
        test_piper_voice(
            piper_test_text_var.get(),
            model_file=model,
            voice_name=voice,
            length_scale=piper_length_scale_var.get(),
            device_index=get_selected_device_index(),
            on_done=_busy_button(piper_test_button)
        )
    piper_test_button = ttk.Button(piper_test_frame, text="Test Voice", command=run_piper_test)
    piper_test_button.grid(row=0, column=1, padx=5, pady=5)

    # --- ZipVoice TTS Tab ---
    zipvoice_main_frame = ttk.LabelFrame(tabs["ZipVoice TTS"], text="ZipVoice Voice Cloning", padding="10")
    zipvoice_main_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    zipvoice_main_frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(zipvoice_main_frame, text="Use as active TTS engine", variable=zipvoice_enabled_var).grid(row=0, column=0, columnspan=3, sticky="w", padx=5)

    ttk.Label(zipvoice_main_frame, text="Model Variant:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(zipvoice_main_frame, zipvoice_model_var, zipvoice_model_var.get() or "zipvoice", "zipvoice", "zipvoice_distill").grid(row=1, column=1, sticky="ew", padx=5)

    ttk.Label(zipvoice_main_frame, text="Backend:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(
        zipvoice_main_frame,
        zipvoice_backend_var,
        zipvoice_backend_var.get() or "torch",
        "torch",
        "onnx",
    ).grid(row=2, column=1, sticky="ew", padx=5)

    ttk.Label(zipvoice_main_frame, text="Sample Voice Prompt:").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    sample_display_values = [sample.display_name for sample in zipvoice_samples] if zipvoice_samples else ["No samples available"]
    zipvoice_sample_combo = ttk.Combobox(
        zipvoice_main_frame,
        textvariable=zipvoice_sample_display_var,
        values=sample_display_values,
        state="readonly" if zipvoice_samples else "disabled"
    )
    zipvoice_sample_combo.grid(row=3, column=1, sticky="ew", padx=5, pady=2)
    ttk.Button(zipvoice_main_frame, text="Open Samples Folder", command=open_zipvoice_samples_folder).grid(row=3, column=2, padx=5, pady=2)

    ttk.Label(zipvoice_main_frame, text="Speed Multiplier:").grid(row=4, column=0, sticky="w", padx=5, pady=2)
    zipvoice_speed_scale = ttk.Scale(zipvoice_main_frame, from_=0.6, to=1.4, orient='horizontal', variable=zipvoice_speed_var)
    zipvoice_speed_scale.grid(row=4, column=1, sticky="ew", padx=5)
    zipvoice_speed_value_label = ttk.Label(zipvoice_main_frame, text=f"{zipvoice_speed_var.get():.2f}")
    zipvoice_speed_value_label.grid(row=4, column=2, padx=5)

    def update_zipvoice_speed_display(*args):
        zipvoice_speed_value_label.config(text=f"{zipvoice_speed_var.get():.2f}")

    zipvoice_speed_var.trace_add("write", lambda *args: update_zipvoice_speed_display())
    update_zipvoice_speed_display()

    def update_zipvoice_preview():
        selected_name = zipvoice_sample_var.get()
        preview_text = "Select a sample to view its reference transcript."
        sample_meta = zipvoice_samples_map.get(selected_name)
        if sample_meta and sample_meta.text_path:
            try:
                preview_text = Path(sample_meta.text_path).read_text(encoding='utf-8').strip()
            except Exception:
                preview_text = "Unable to load transcript for this sample."
        if preview_text:
            preview_text = preview_text.strip()
        if len(preview_text) > 240:
            preview_text = preview_text[:237] + "..."
        zipvoice_prompt_preview_var.set(preview_text or "Select a sample to view its reference transcript.")

    def handle_zipvoice_sample_change(event=None):
        selected_display = zipvoice_sample_display_var.get()
        selected_name = zipvoice_display_to_name.get(selected_display)
        if selected_name:
            zipvoice_sample_var.set(selected_name)
        update_zipvoice_preview()

    if zipvoice_samples:
        zipvoice_sample_combo.bind("<<ComboboxSelected>>", handle_zipvoice_sample_change)

    zipvoice_preview_frame = ttk.LabelFrame(tabs["ZipVoice TTS"], text="Prompt Transcript Preview", padding="10")
    zipvoice_preview_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    zipvoice_preview_frame.columnconfigure(0, weight=1)
    ttk.Label(zipvoice_preview_frame, textvariable=zipvoice_prompt_preview_var, wraplength=460, justify="left").grid(row=0, column=0, sticky="w", padx=5)

    zipvoice_test_frame = ttk.LabelFrame(tabs["ZipVoice TTS"], text="Test ZipVoice Voice", padding="10")
    zipvoice_test_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
    zipvoice_test_frame.columnconfigure(0, weight=1)
    zipvoice_test_text_var = tk.StringVar(window, value="This is a ZipVoice cloning test.")
    ttk.Entry(zipvoice_test_frame, textvariable=zipvoice_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)

    def run_zipvoice_test():
        if not zipvoice_sample_var.get():
            messagebox.showwarning("ZipVoice Samples", "No ZipVoice sample is selected. Add samples to test voice cloning.")
            return
        test_settings = dict(zipvoice_config)
        test_settings.update({
            'enabled': True,
            'sample_name': zipvoice_sample_var.get(),
            'model_name': zipvoice_model_var.get(),
            'backend': zipvoice_backend_var.get(),
            'speed': zipvoice_speed_var.get(),
        })
        test_zipvoice_voice(zipvoice_test_text_var.get(), test_settings, device_index=get_selected_device_index(),
                            on_done=_busy_button(zipvoice_test_button))

    zipvoice_test_button = ttk.Button(
        zipvoice_test_frame,
        text="Test Voice",
        command=run_zipvoice_test,
        state="normal" if zipvoice_samples else "disabled"
    )
    zipvoice_test_button.grid(row=0, column=1, padx=5, pady=5)
    ttk.Label(zipvoice_test_frame, text="Note: first test synthesizes in a subprocess with a cold model load — may take minutes.").grid(row=1, column=0, columnspan=2, sticky="w", padx=5, pady=2)

    update_zipvoice_preview()

    # --- Pocket TTS Tab (built in gui/settings_tabs.py) ---
    build_pocket_tab(
        tabs["Pocket TTS"], window,
        pocket_enabled_var=pocket_enabled_var,
        pocket_voice_var=pocket_voice_var,
        pocket_hf_token_var=pocket_hf_token_var,
        pocket_streaming_var=pocket_streaming_var,
        get_selected_device_index=get_selected_device_index,
    )

    # --- NeuTTS Mini 1 Tab (built in gui/settings_tabs.py) ---
    build_neutts_tab(
        tabs["NeuTTS Mini 1"], window,
        neutts_enabled_var=neutts_enabled_var,
        neutts_voice_var=neutts_voice_var,
        neutts_hf_token_var=neutts_hf_token_var,
        neutts_language_var=neutts_language_var,
        get_selected_device_index=get_selected_device_index,
    )

    # --- Hardware Tab (built in gui/settings_tabs.py) ---
    build_hardware_tab(
        tabs["Hardware"], window,
        kokoro_execution_provider_var=kokoro_execution_provider_var,
        piper_execution_provider_var=piper_execution_provider_var,
        whisper_execution_provider_var=whisper_execution_provider_var,
        whisper_model_var=whisper_model_var,
        whisper_language_var=whisper_language_var,
        whisper_vad_var=whisper_vad_var,
        whisper_vad_threshold_var=whisper_vad_threshold_var,
        whisper_temp_inc_var=whisper_temp_inc_var,
        stt_engine_var=stt_engine_var,
    )

    # --- Audio I/O Tab ---
    audio_io_frame = ttk.Frame(tabs["Audio I/O"], padding="10")
    audio_io_frame.pack(expand=True, fill="both")

    mic_frame = ttk.LabelFrame(audio_io_frame, text="Microphone (Input)", padding="10")
    mic_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    mic_frame.columnconfigure(1, weight=1)

    def test_selected_mic():
        device_index = get_selected_input_device_index()
        if device_index is None or device_index < 0:
            messagebox.showwarning("No Microphone Selected", "Please select a microphone first.", parent=window)
            return

        def _run_test():
            try:
                rms, peak = test_input_device(device_index)
            except Exception as e:
                window.after(0, lambda: messagebox.showerror("Mic Test Failed", str(e), parent=window))
                return
            verdict = "signal detected - mic is working." if peak > 0.01 else "no signal (silence) - check the mic / try speaking closer."
            window.after(0, lambda: messagebox.showinfo(
                "Mic Test",
                f"Device: {mic_desc_var.get()}\nRMS level: {rms:.3f}\nPeak level: {peak:.3f}\n\n{verdict}",
                parent=window,
            ))

        threading.Thread(target=_run_test, daemon=True).start()

    # --- Live mic level meter (logic in gui/mic_level.py) ---
    mic_level_meter = MicLevelMeter(window, mic_level_enabled_var, mic_level_text_var, get_selected_input_device_index)

    def _on_mic_level_toggled():
        mic_level_meter.toggle()

    def _on_mic_changed(*_args):
        mic_level_meter.on_device_changed()

    ttk.Label(mic_frame, text="Input Device:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    mic_menu = ttk.OptionMenu(mic_frame, mic_desc_var, initial_input_device_desc or "Select a device", *(input_device_map.keys()), command=_on_mic_changed)
    mic_menu.grid(row=0, column=1, sticky="ew", padx=5)

    def refresh_input_devices():
        nonlocal input_device_map, input_index_map
        current = mic_desc_var.get()
        fresh = get_input_devices()
        input_device_map = {name: index for name, index in fresh.items()}
        try:
            input_device_map = _mark_default(input_device_map, get_default_input_device_index())
        except Exception:
            pass
        input_index_map = {index: name for name, index in input_device_map.items()}
        menu = mic_menu["menu"]
        menu.delete(0, "end")
        for desc in input_device_map:
            menu.add_command(label=desc, command=lambda v=desc: mic_desc_var.set(v))
        if current in input_device_map:
            mic_desc_var.set(current)

    ttk.Button(mic_frame, text="Refresh", command=refresh_input_devices).grid(row=0, column=2, sticky="e", padx=5)
    ttk.Checkbutton(mic_frame, text="Show live level", variable=mic_level_enabled_var, command=_on_mic_level_toggled).grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Button(mic_frame, text="Test Mic", command=test_selected_mic).grid(row=1, column=1, sticky="e", padx=5, pady=5)
    mic_level_progress = ttk.Progressbar(mic_frame, mode="determinate", maximum=100, value=0)
    mic_level_progress.grid(row=2, column=0, columnspan=2, sticky="ew", padx=5, pady=2)
    mic_level_meter.progress = mic_level_progress
    ttk.Label(mic_frame, textvariable=mic_level_text_var).grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=2)
    ttk.Checkbutton(mic_frame, text="Clean up audio before transcription (Nemotron RE-USE)", variable=enhance_enabled_var).grid(row=4, column=0, columnspan=2, sticky="w", padx=5, pady=2)
    if enhance_enabled_var.get():
        from core.audio_enhance import enhancement_available as _enhance_available
        if not _enhance_available():
            ttk.Label(mic_frame, text="RE-USE unavailable (missing speech_cpp binary or model) — cleanup will be skipped.").grid(row=5, column=0, columnspan=2, sticky="w", padx=5, pady=2)

    speaker_frame = ttk.LabelFrame(audio_io_frame, text="Global TTS Output Speaker", padding="10")
    speaker_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    speaker_frame.columnconfigure(1, weight=1)
    ttk.Label(speaker_frame, text="Output Device:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    speaker_menu = ttk.OptionMenu(speaker_frame, speaker_desc_var, initial_output_device_desc or "Select a device", *(output_device_map.keys()))
    speaker_menu.grid(row=0, column=1, sticky="ew", padx=5)

    def refresh_output_devices():
        nonlocal output_device_map, output_index_map
        current = speaker_desc_var.get()
        fresh = get_output_devices()
        output_device_map = {name: index for name, index in fresh.items()}
        try:
            output_device_map = _mark_default(output_device_map, get_default_output_device_index())
        except Exception:
            pass
        output_index_map = {index: name for name, index in output_device_map.items()}
        menu = speaker_menu["menu"]
        menu.delete(0, "end")
        for desc in output_device_map:
            menu.add_command(label=desc, command=lambda v=desc: speaker_desc_var.set(v))
        if current in output_device_map:
            speaker_desc_var.set(current)

    ttk.Button(speaker_frame, text="Refresh", command=refresh_output_devices).grid(row=0, column=2, sticky="e", padx=5)
    ttk.Button(speaker_frame, text="Test Speaker", command=lambda: play_test_sound(device_index=get_selected_device_index())).grid(row=1, column=1, sticky="e", padx=5, pady=5)
    ttk.Label(speaker_frame, text="Note: SAPI tests play through the Windows default output device.").grid(row=2, column=0, columnspan=2, sticky="w", padx=5, pady=2)

    # --- Lazy Audio I/O population on first visit ---
    _audio_lazy_loaded = [False]
    def _preselect_device(var, device_map, index_map, saved_index, saved_name):
        desc = index_map.get(saved_index)
        if desc is None and saved_name:
            for k in device_map:
                raw = k.split(': ', 1)[1] if ': ' in k else k
                if raw.removesuffix(" (default)") == saved_name:
                    desc = k
                    break
        if desc is None:
            for k in device_map:
                if k.endswith(" (default)"):
                    desc = k
                    break
        if desc:
            var.set(desc)

    def _lazy_audio_init(*_args):
        if _audio_lazy_loaded[0]:
            return
        try:
            if notebook.tab(notebook.select(), "text") != "Audio I/O":
                return
        except Exception:
            return
        _audio_lazy_loaded[0] = True
        refresh_input_devices()
        _preselect_device(mic_desc_var, input_device_map, input_index_map,
                          config.get('input_device_index'), config.get('input_device_name'))
        refresh_output_devices()
        _audio_cfg = config.get('audio', {})
        _preselect_device(speaker_desc_var, output_device_map, output_index_map,
                          _audio_cfg.get('output_device_index'), _audio_cfg.get('output_device_name') or '')

    notebook.bind("<<NotebookTabChanged>>", _lazy_audio_init, add="+")

    tts_provider_frame = ttk.LabelFrame(audio_io_frame, text="TTS Provider", padding="10")
    tts_provider_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
    tts_provider_frame.columnconfigure(1, weight=1)
    ttk.Label(tts_provider_frame, text="Active TTS Provider:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(tts_provider_frame, active_tts_provider_var, active_tts_provider_var.get(), "Windows SAPI", "OpenAI", "Kokoro TTS", "Piper TTS", "ZipVoice TTS", "Pocket TTS", "NeuTTS Mini 1").grid(row=0, column=1, sticky="ew", padx=5)

    tts_behavior_frame = ttk.LabelFrame(audio_io_frame, text="TTS Behavior", padding="10")
    tts_behavior_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=5)
    ttk.Checkbutton(tts_behavior_frame, text="Automatically speak transcription result", variable=speak_transcription_var).pack(anchor="w")

    # --- Model Management Tab ---
    piper_models_frame = ttk.LabelFrame(tabs["Models"], text="Piper TTS Models", padding="10")
    piper_models_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    piper_models_frame.columnconfigure(0, weight=1)

    piper_model_listbox = tk.Listbox(piper_models_frame, height=6, bg=entry_bg, fg=theme_fg, highlightthickness=0)
    piper_model_listbox.grid(row=0, column=0, columnspan=2, sticky="ew", padx=5, pady=5)

    def refresh_piper_model_list():
        piper_model_listbox.delete(0, tk.END)
        for model_file in get_piper_model_files():
            piper_model_listbox.insert(tk.END, model_file)
        # Also refresh the main dropdown
        refresh_piper_model_dropdown()

    refresh_piper_model_list()

    def handle_import_models():
        if import_piper_models():
            refresh_piper_model_list()

    def delete_selected_piper_model():
        selected_indices = piper_model_listbox.curselection()
        if not selected_indices:
            messagebox.showwarning("No Selection", "Please select a model to delete.")
            return
        
        selected_model = piper_model_listbox.get(selected_indices[0])
        if delete_piper_model(selected_model):
            refresh_piper_model_list()
            piper_model_file_var.set('')

    # Create a frame for the buttons
    model_buttons_frame = ttk.Frame(piper_models_frame)
    model_buttons_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    model_buttons_frame.columnconfigure(0, weight=1)
    model_buttons_frame.columnconfigure(1, weight=1)
    model_buttons_frame.columnconfigure(2, weight=1)

    import_button = ttk.Button(model_buttons_frame, text="Import Model(s)...", command=handle_import_models)
    import_button.grid(row=0, column=0, sticky="w", padx=5)

    delete_button = ttk.Button(model_buttons_frame, text="Delete Selected", command=delete_selected_piper_model)
    delete_button.grid(row=0, column=1, sticky="w", padx=5)

    def open_piper_models_page():
        webbrowser.open("https://huggingface.co/rhasspy/piper-voices/tree/main")

    download_button = ttk.Button(model_buttons_frame, text="Find More Models...", command=open_piper_models_page)
    download_button.grid(row=0, column=2, sticky="e", padx=5)

    # --- API Tab (built in gui/settings_tabs.py) ---
    build_api_tab(tabs["API"], api_enabled_var=api_enabled_var, api_auto_start_var=api_auto_start_var,
                  api_port_var=api_port_var, api_host_var=api_host_var, api_token_var=api_token_var)

    # --- MCP Tab (built in gui/settings_tabs.py) ---
    _mcp_vars = build_mcp_tab(tabs["MCP"], window, config, entry_bg, theme_fg)
    mcp_auto_start_var = _mcp_vars.auto_start_var
    mcp_host_var = _mcp_vars.host_var
    mcp_port_var = _mcp_vars.port_var

    # --- About Tab ---
    from core.version import APP_NAME, __version__ as _app_version, REPO_URL as _repo_url
    _about_frame = ttk.LabelFrame(tabs["About"], text=f"About {APP_NAME} {_app_version}", padding="10")
    _about_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    _about_frame.columnconfigure(0, weight=1)
    import platform as _platform
    from core.utils import get_config_path as _get_cfg_path
    _cfg_path = str(_get_cfg_path())
    _log_path = os.path.join(os.path.dirname(_cfg_path), "logs", "vibetype.log")
    _about_text = tk.Text(_about_frame, height=16, wrap=tk.WORD, relief=tk.SOLID, borderwidth=1,
                          bg=entry_bg, fg=theme_fg, insertbackground=theme_fg)
    _about_text.grid(row=0, column=0, columnspan=3, sticky="ew", padx=5, pady=5)
    _about_text.insert("1.0", (
        f"{APP_NAME} {_app_version}\n"
        f"Voice dictation, AI text processing and multi-engine TTS — local-first.\n\n"
        f"Python: {_platform.python_version()}  |  Platform: {_platform.system()} {_platform.release()}\n"
        f"Config: {_cfg_path}\n"
        f"Log file: {_log_path}\n"
        f"Repository: {_repo_url}\n\n"
        "Engines: Whisper (whisper.cpp) / Parakeet (speech.cpp) STT · "
        "Kokoro / Piper / ZipVoice / SAPI / OpenAI TTS · RE-USE audio cleanup.\n"
        "See docs/APP_AUDIT.md for the current audit status and docs/V2_PLAN.md for the roadmap."
    ))
    _about_text.configure(state="disabled")
    ttk.Button(_about_frame, text="Open GitHub", command=lambda: webbrowser.open(_repo_url)).grid(row=1, column=0, sticky="w", padx=5, pady=5)
    ttk.Button(_about_frame, text="Open Log Folder", command=lambda: os.startfile(os.path.dirname(_log_path)) if os.name == 'nt' else None).grid(row=1, column=1, sticky="w", padx=5, pady=5)
    ttk.Button(_about_frame, text="Open Config Folder", command=lambda: os.startfile(os.path.dirname(_cfg_path)) if os.name == 'nt' else None).grid(row=1, column=2, sticky="w", padx=5, pady=5)

    # --- Save and Cancel Buttons ---
    def on_save():
        # Reload-merge: apply edits onto the CURRENT config file so changes
        # made elsewhere (e.g. tray toggles) while this window was open are
        # not clobbered by the stale window-open snapshot.
        config = load_config()
        config['theme'] = theme_var.get()
        config['enable_text_injection'] = enable_text_injection_var.get()

        api_config_save = config.setdefault('api', {})
        api_config_save['enabled'] = api_enabled_var.get()
        api_config_save['auto_start'] = api_auto_start_var.get()
        try:
            api_config_save['port'] = int(api_port_var.get())
        except (TypeError, ValueError):
            pass  # keep previously saved port on invalid entry
        api_config_save['host'] = api_host_var.get().strip() or '127.0.0.1'
        api_config_save['token'] = api_token_var.get().strip()

        ollama_config_save = config.setdefault('ai_providers', {}).setdefault('Ollama', {})
        ollama_config_save['enabled'] = ollama_enabled_var.get()
        ollama_config_save['api_url'] = ollama_url_var.get()
        if ollama_model_var.get() and ollama_model_var.get() != "No models found":
            ollama_config_save['model'] = ollama_model_var.get()
        config['active_ai_provider'] = active_ai_provider_var.get()
        _cohere_save = config.setdefault('ai_providers', {}).setdefault('Cohere', {})
        _cohere_save['enabled'] = cohere_enabled_var.get()
        _cohere_save['api_key'] = cohere_api_key_var.get()
        if cohere_model_var.get().strip():
            _cohere_save['model'] = cohere_model_var.get().strip()
        ollama_config_save['speak_response'] = ai_speak_response_var.get()
        ollama_config_save['use_thinking_fillers'] = use_thinking_fillers_var.get()
        ollama_config_save['webhook_enabled'] = webhook_enabled_var.get()
        ollama_config_save['webhook_url'] = webhook_url_var.get()
        
        prompts = {}
        for mode, text_widget in ai_prompt_entries.items():
            prompts[mode] = text_widget.get("1.0", tk.END).strip()
        ollama_config_save['prompts'] = prompts

        config['active_tts_provider'] = active_tts_provider_var.get()
        config.setdefault('tts_providers', {}).setdefault('Windows SAPI', {})['enabled'] = sapi_enabled_var.get()
        config.setdefault('tts_providers', {}).setdefault('Windows SAPI', {})['voice_index'] = sapi_voice_map.get(sapi_voice_desc_var.get(), 0)
        config.setdefault('tts_providers', {}).setdefault('Windows SAPI', {})['rate'] = sapi_rate_var.get()
        config.setdefault('tts_providers', {}).setdefault('Windows SAPI', {})['volume'] = sapi_volume_var.get()
        config.setdefault('tts_providers', {}).setdefault('OpenAI', {})['enabled'] = openai_enabled_var.get()
        config.setdefault('tts_providers', {}).setdefault('OpenAI', {})['api_key'] = openai_api_key_var.get()
        config.setdefault('tts_providers', {}).setdefault('OpenAI', {})['voice'] = openai_voice_var.get()
        config.setdefault('tts_providers', {}).setdefault('OpenAI', {})['speed'] = openai_speed_var.get()
        
        kokoro_config_save = config.setdefault('tts_providers', {}).setdefault('Kokoro TTS', {})
        kokoro_config_save['enabled'] = kokoro_enabled_var.get()
        kokoro_config_save['model_file'] = kokoro_model_file_var.get()
        kokoro_config_save['language'] = kokoro_language_var.get()
        if kokoro_voice_var.get():
            kokoro_config_save['voice'] = kokoro_voice_var.get()
        kokoro_config_save['enable_voice_blending'] = kokoro_enable_blending_var.get()
        for _vk, _vv in (('voice_2', kokoro_voice_2_var), ('voice_3', kokoro_voice_3_var),
                         ('voice_4', kokoro_voice_4_var), ('voice_5', kokoro_voice_5_var)):
            if _vv.get() and _vv.get() != "No voices for this language":
                kokoro_config_save[_vk] = _vv.get()
        kokoro_config_save['enable_voice_2'] = kokoro_enable_voice_2_var.get()
        kokoro_config_save['enable_voice_3'] = kokoro_enable_voice_3_var.get()
        kokoro_config_save['enable_voice_4'] = kokoro_enable_voice_4_var.get()
        kokoro_config_save['enable_voice_5'] = kokoro_enable_voice_5_var.get()
        kokoro_config_save['voice_weight_1'] = kokoro_voice_weight_1_var.get()
        kokoro_config_save['voice_weight_2'] = kokoro_voice_weight_2_var.get()
        kokoro_config_save['voice_weight_3'] = kokoro_voice_weight_3_var.get()
        kokoro_config_save['voice_weight_4'] = kokoro_voice_weight_4_var.get()
        kokoro_config_save['voice_weight_5'] = kokoro_voice_weight_5_var.get()

        config.setdefault('tts_providers', {}).setdefault('Piper TTS', {})['enabled'] = piper_enabled_var.get()
        config.setdefault('tts_providers', {}).setdefault('Piper TTS', {})['model'] = piper_model_file_var.get()
        if piper_voice_var.get():
            config.setdefault('tts_providers', {}).setdefault('Piper TTS', {})['voice'] = piper_voice_var.get()
        config.setdefault('tts_providers', {}).setdefault('Piper TTS', {})['length_scale'] = piper_length_scale_var.get()

        zipvoice_config_save = config.setdefault('tts_providers', {}).setdefault('ZipVoice TTS', {})
        zipvoice_config_save['enabled'] = zipvoice_enabled_var.get()
        zipvoice_config_save['sample_name'] = zipvoice_sample_var.get()
        zipvoice_config_save['model_name'] = zipvoice_model_var.get()
        zipvoice_config_save['backend'] = (zipvoice_backend_var.get() or 'torch').lower()
        zipvoice_config_save['speed'] = float(zipvoice_speed_var.get())
        _pocket_save = config.setdefault('tts_providers', {}).setdefault('Pocket TTS', {})
        _pocket_save['enabled'] = pocket_enabled_var.get()
        _pocket_save['voice'] = pocket_voice_var.get()
        _pocket_save['hf_token'] = pocket_hf_token_var.get().strip()
        _pocket_save['streaming'] = pocket_streaming_var.get()
        _neutts_save = config.setdefault('tts_providers', {}).setdefault('NeuTTS Mini 1', {})
        _neutts_save['enabled'] = neutts_enabled_var.get()
        _neutts_save['voice'] = neutts_voice_var.get()
        _neutts_save['hf_token'] = neutts_hf_token_var.get().strip()
        _neutts_save['language'] = neutts_language_var.get()

        hardware_config_save = config.setdefault('hardware', {})
        hardware_config_save['kokoro_execution_provider'] = kokoro_execution_provider_var.get()
        hardware_config_save['piper_execution_provider'] = piper_execution_provider_var.get()
        hardware_config_save['whisper_execution_provider'] = whisper_execution_provider_var.get()
        if whisper_model_var.get():
            config['whisper_model'] = whisper_model_var.get()
        if whisper_language_var.get():
            config['language'] = whisper_language_var.get()
        config.setdefault('audio', {})['whisper_vad'] = whisper_vad_var.get()
        try:
            config.setdefault('audio', {})['whisper_vad_threshold'] = float(whisper_vad_threshold_var.get())
        except (TypeError, ValueError):
            pass
        _temp_inc_raw = whisper_temp_inc_var.get().strip()
        if _temp_inc_raw:
            try:
                config['whisper_temp_inc'] = float(_temp_inc_raw)
            except ValueError:
                pass
        else:
            config['whisper_temp_inc'] = None
        config.setdefault('audio', {})['stt_engine'] = stt_engine_var.get() or 'whisper'
        
        # Same guard as the mic: never clobber a saved output device with
        # None / the -1 "No devices found" sentinel when nothing valid is selected.
        selected_output_index = get_selected_device_index()
        if selected_output_index is not None and selected_output_index >= 0:
            config.setdefault('audio', {})['output_device_index'] = selected_output_index
            _spk_desc = speaker_desc_var.get()
            _spk_name = _spk_desc.split(': ', 1)[1] if ': ' in _spk_desc else _spk_desc
            _spk_name = _spk_name.removesuffix(" (default)")
            config.setdefault('audio', {})['output_device_name'] = _spk_name
            _spk_hostapi = ""
            for _d in get_output_device_details():
                if _d['index'] == selected_output_index:
                    _spk_hostapi = _d['hostapi']
                    break
            config.setdefault('audio', {})['output_device_hostapi'] = _spk_hostapi
        config.setdefault('audio', {})['speak_transcription_result'] = speak_transcription_var.get()
        config.setdefault('audio', {})['enhance_enabled'] = enhance_enabled_var.get()
        # Only overwrite the mic choice when a real device is selected, so
        # saving unrelated settings never clobbers a previously saved mic.
        selected_input_index = get_selected_input_device_index()
        if selected_input_index is not None and selected_input_index >= 0:
            config['input_device_index'] = selected_input_index
            # Also persist the device by name+host API so index reshuffles
            # on replug don't silently switch microphones.
            _mic_desc = mic_desc_var.get()
            _mic_name = _mic_desc.split(': ', 1)[1] if ': ' in _mic_desc else _mic_desc
            _mic_name = _mic_name.removesuffix(" (default)")
            config['input_device_name'] = _mic_name
            _hostapi = ""
            for _d in get_input_device_details():
                if _d['index'] == selected_input_index:
                    _hostapi = _d['hostapi']
                    break
            config['input_device_hostapi'] = _hostapi
        try:
            config.setdefault('history', {})['transcript_limit'] = int(transcript_limit_var.get())
        except (TypeError, ValueError):
            pass
        config.setdefault('user_experience', {})['show_status_overlay'] = show_status_overlay_var.get()
        
        privacy_config_save = config.setdefault('privacy', {})
        privacy_config_save['clipboard_privacy'] = clipboard_privacy_var.get()
        privacy_config_save['local_only_mode'] = local_only_mode_var.get()
        privacy_config_save['enable_hotkeys'] = enable_hotkeys_var.get()
        privacy_config_save['enable_microphone'] = enable_microphone_var.get()

        new_hotkeys = {}
        for action, hotkey_vars in hotkeys_vars.items():
            new_hotkeys[action] = [var.get() for var in hotkey_vars if var.get()]
        config['hotkeys'] = new_hotkeys

        # Persist MCP settings
        mcp_cfg = config.setdefault('mcp', {})
        mcp_cfg['auto_start'] = mcp_auto_start_var.get()
        mcp_cfg['host'] = mcp_host_var.get().strip() or '127.0.0.1'
        try:
            mcp_cfg['port'] = int(mcp_port_var.get())
        except (TypeError, ValueError):
            pass  # keep previously saved port on invalid entry
        # Apply immediately for future launches
        set_mcp_auto_start(mcp_auto_start_var.get())

        save_config(config)
        window.destroy()
        # on_save_callback (tray) live-applies theme/hotkeys/services, so no
        # app restart is needed for settings changes anymore.
        if on_save_callback: on_save_callback()
        messagebox.showinfo("Settings Saved", "Settings saved. Changes applied.")

    button_frame = ttk.Frame(main_frame)
    # Pack BEFORE the notebook in the pack order: the notebook is packed
    # expand=True first, which used to starve this bottom bar to 1px when
    # tab content requested more height than the window (Save/Cancel lost).
    button_frame.pack(side="bottom", fill="x", padx=10, pady=10, anchor="se", before=notebook)
    ttk.Button(button_frame, text="Save", command=on_save).pack(side=tk.RIGHT, padx=5)
    # Deferred lookup so Cancel goes through the _cleanup_and_destroy override
    # installed below (binding window.destroy here would capture the original
    # method and skip mic-meter/MCP-callback cleanup).
    ttk.Button(button_frame, text="Cancel", command=lambda: window.destroy()).pack(side=tk.RIGHT)

    original_destroy = window.destroy

    def _cleanup_and_destroy():
        if mic_level_meter is not None:
            mic_level_meter.stop()
        register_mcp_log_callback(None)
        try:
            original_destroy()
        except tk.TclError:
            pass

    window.destroy = _cleanup_and_destroy
    window.protocol("WM_DELETE_WINDOW", window.destroy)
    if open_tab and open_tab in tabs:
        try:
            notebook.select(tabs[open_tab])
        except Exception:
            pass
    return window
