# gui/settings_tabs.py
"""Tab builders extracted from settings_window.py (audit Phase 3 split).

Each builder creates its tab content from the parent frame, tk variables
(created in create_settings_window), and returns any variables the save
handler needs. Builders keep the original 4-space body indentation.
"""
import os
import json
import threading
from types import SimpleNamespace
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

import requests

from core.app_state import (
    register_mcp_log_callback,
    start_mcp, stop_mcp, restart_mcp, is_mcp_running,
    get_mcp_log_history, clear_mcp_log_history,
)
from core.api_manager import (
    start_api_server, stop_api_server, restart_api_server, is_api_running,
)


def build_api_tab(tab, *, api_enabled_var, api_auto_start_var, api_port_var,
                  api_host_var, api_token_var):
    # --- API Tab ---
    api_server_frame = ttk.LabelFrame(tab, text="API Server Settings", padding="10")
    api_server_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    api_server_frame.columnconfigure(1, weight=1)

    ttk.Checkbutton(api_server_frame, text="Enable API Server", variable=api_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)
    ttk.Checkbutton(api_server_frame, text="Start Server Automatically on Startup", variable=api_auto_start_var).grid(row=1, column=0, columnspan=2, sticky="w", padx=5)

    ttk.Label(api_server_frame, text="Server Port:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(api_server_frame, textvariable=api_port_var, width=10).grid(row=2, column=1, sticky="ew", padx=5)

    ttk.Label(api_server_frame, text="Bind Host:").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(api_server_frame, textvariable=api_host_var, width=10).grid(row=3, column=1, sticky="ew", padx=5)

    ttk.Label(api_server_frame, text="API Token (optional):").grid(row=4, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(api_server_frame, textvariable=api_token_var, width=10, show="*").grid(row=4, column=1, sticky="ew", padx=5)

    # --- API Server Status Indicator ---
    api_status_var = tk.StringVar()
    api_status_label = ttk.Label(api_server_frame, textvariable=api_status_var, font=("Segoe UI", 10, "bold"))
    api_status_label.grid(row=5, column=0, columnspan=2, sticky="w", padx=5, pady=5)

    def update_api_status():
        status = is_api_running()
        if status == "running":
            api_status_var.set("API Server: Running")
            api_status_label.configure(foreground="green")
        elif status == "error":
            api_status_var.set("API Server: Error")
            api_status_label.configure(foreground="orange")
        else:
            api_status_var.set("API Server: Stopped")
            api_status_label.configure(foreground="red")
        # Poll every 10 seconds (was 3 seconds)
        api_status_label.after(10000, update_api_status)

    update_api_status()

    api_controls_frame = ttk.LabelFrame(tab, text="Server Controls", padding="10")
    api_controls_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    api_controls_frame.columnconfigure(0, weight=1)
    api_controls_frame.columnconfigure(1, weight=1)
    api_controls_frame.columnconfigure(2, weight=1)

    def start_and_update():
        start_api_server()
        update_api_status()
    def stop_and_update():
        stop_api_server()
        update_api_status()
    def restart_and_update():
        restart_api_server()
        update_api_status()

    ttk.Button(api_controls_frame, text="Start Server", command=start_and_update).grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    ttk.Button(api_controls_frame, text="Stop Server", command=stop_and_update).grid(row=0, column=1, sticky="ew", padx=5, pady=5)
    ttk.Button(api_controls_frame, text="Restart Server", command=restart_and_update).grid(row=0, column=2, sticky="ew", padx=5, pady=5)


def build_mcp_tab(tab, window, config, entry_bg, theme_fg):
    # --- MCP Tab ---
    mcp_frame = ttk.LabelFrame(tab, text="MCP Server", padding="10")
    mcp_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    mcp_frame.columnconfigure(1, weight=1)

    mcp_auto_start_var = tk.BooleanVar(window, value=config.get('mcp', {}).get('auto_start', False))
    ttk.Checkbutton(mcp_frame, text="Auto-start MCP server on launch", variable=mcp_auto_start_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)

    mcp_host_var = tk.StringVar(window, value=config.get('mcp', {}).get('host', '127.0.0.1'))
    mcp_port_var = tk.StringVar(window, value=str(config.get('mcp', {}).get('port', 9032)))
    ttk.Label(mcp_frame, text="Bind Host:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(mcp_frame, textvariable=mcp_host_var, width=14).grid(row=1, column=1, sticky="ew", padx=5)
    ttk.Label(mcp_frame, text="Port:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(mcp_frame, textvariable=mcp_port_var, width=14).grid(row=2, column=1, sticky="ew", padx=5)

    mcp_status_label = ttk.Label(mcp_frame, text="MCP Status: Unknown")
    mcp_status_label.grid(row=3, column=0, sticky="w", padx=5, pady=2)

    mcp_log_panel = tk.Text(mcp_frame, height=10, wrap=tk.WORD, relief=tk.SOLID, borderwidth=1, bg=entry_bg, fg=theme_fg, insertbackground=theme_fg)
    mcp_log_panel.grid(row=4, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
    mcp_log_panel.configure(state="disabled") # Start disabled

    def populate_mcp_log():
        mcp_log_panel.configure(state="normal")
        mcp_log_panel.delete(1.0, tk.END)
        for line in get_mcp_log_history():
            mcp_log_panel.insert(tk.END, line + "\n")
        mcp_log_panel.yview(tk.END)
        mcp_log_panel.configure(state="disabled")

    def append_mcp_log(line):
        def _append():
            try:
                mcp_log_panel.configure(state="normal")
                mcp_log_panel.insert(tk.END, line + "\n")
                mcp_log_panel.yview(tk.END)
                mcp_log_panel.configure(state="disabled")
            except tk.TclError:
                # The window was likely closed; ignore updates
                pass

        if threading.current_thread() is threading.main_thread():
            _append()
        else:
            try:
                window.after(0, _append)
            except tk.TclError:
                pass

    register_mcp_log_callback(append_mcp_log)
    populate_mcp_log() # Populate with history on open

    def update_mcp_status():
        running = is_mcp_running()
        mcp_status_label.config(text=f"MCP Status: {'Running' if running else 'Stopped'}")
    update_mcp_status()

    ttk.Button(mcp_frame, text="Start MCP", command=lambda: [start_mcp(), update_mcp_status()]).grid(row=5, column=0, sticky="ew", padx=5, pady=5)
    ttk.Button(mcp_frame, text="Stop MCP", command=lambda: [stop_mcp(), update_mcp_status()]).grid(row=5, column=1, sticky="ew", padx=5, pady=5)
    ttk.Button(mcp_frame, text="Restart MCP", command=lambda: [restart_mcp(), update_mcp_status()]).grid(row=6, column=0, sticky="ew", padx=5, pady=5)
    ttk.Button(mcp_frame, text="Clear Logs", command=lambda: [clear_mcp_log_history(), populate_mcp_log()]).grid(row=6, column=1, sticky="ew", padx=5, pady=5)

    def ping_mcp():
        host = mcp_host_var.get().strip() or '127.0.0.1'
        try:
            port = int(mcp_port_var.get())
        except (TypeError, ValueError):
            port = 9032
        url = f"http://{host}:{port}/health"
        try:
            r = requests.get(url, timeout=2.0)
            ok = (r.status_code == 200 and r.text.strip().lower() == 'ok')
            if ok:
                append_mcp_log(f"[GUI] MCP /health OK at {url}")
                mcp_status_label.config(text="MCP Status: Healthy", foreground="green")
                messagebox.showinfo("MCP Health", f"OK: {url}")
            else:
                append_mcp_log(f"[GUI] MCP /health BAD ({r.status_code}) at {url}")
                mcp_status_label.config(text="MCP Status: Running (Health check failed)", foreground="orange")
                messagebox.showwarning("MCP Health", f"Unexpected response ({r.status_code}): {r.text}")
        except Exception as e:
            append_mcp_log(f"[GUI] MCP /health ERROR: {e}")
            mcp_status_label.config(text="MCP Status: Stopped or Unreachable", foreground="red")
            messagebox.showerror("MCP Health", str(e))

    def mcp_test_speak():
        host = mcp_host_var.get().strip() or '127.0.0.1'
        try:
            port = int(mcp_port_var.get())
        except (TypeError, ValueError):
            port = 9032
        url = f"http://{host}:{port}/speak"
        payload = {"text": "Hello from VibeType MCP test."}
        try:
            r = requests.post(url, json=payload, timeout=3.0)
            if r.status_code in (200, 202):
                append_mcp_log("[GUI] MCP /speak accepted (test message queued)")
                messagebox.showinfo("MCP Test Speak", "Test message queued for playback.")
            else:
                append_mcp_log(f"[GUI] MCP /speak failed ({r.status_code}): {r.text}")
                messagebox.showwarning("MCP Test Speak", f"Failed: {r.status_code}\n{r.text}")
        except Exception as e:
            append_mcp_log(f"[GUI] MCP /speak ERROR: {e}")
            messagebox.showerror("MCP Test Speak", str(e))

    ttk.Button(mcp_frame, text="Ping MCP /health", command=ping_mcp).grid(row=7, column=0, sticky="ew", padx=5, pady=5)
    ttk.Button(mcp_frame, text="Test Speak (Hello)", command=mcp_test_speak).grid(row=7, column=1, sticky="ew", padx=5, pady=5)

    def mcp_test_speak_batch():
        host = mcp_host_var.get().strip() or '127.0.0.1'
        try:
            port = int(mcp_port_var.get())
        except (TypeError, ValueError):
            port = 9032
        url = f"http://{host}:{port}/speak_batch"
        payload = {
            "items": [
                {"text": "This is the first message."},
                {"text": "This is the second message, spoken after the first."},
                {"text": "And this is the final message."}
            ]
        }
        try:
            r = requests.post(url, json=payload, timeout=5.0)
            if r.status_code in (200, 202):
                append_mcp_log(f"[GUI] MCP /speak_batch accepted ({len(payload['items'])} items)")
                messagebox.showinfo("MCP Test Speak Batch", f"Batch of {len(payload['items'])} messages queued for sequential playback.")
            else:
                append_mcp_log(f"[GUI] MCP /speak_batch failed ({r.status_code}): {r.text}")
                messagebox.showwarning("MCP Test Speak Batch", f"Failed: {r.status_code}\n{r.text}")
        except Exception as e:
            append_mcp_log(f"[GUI] MCP /speak_batch ERROR: {e}")
            messagebox.showerror("MCP Test Speak Batch", str(e))

    def mcp_test_phonemes():
        host = mcp_host_var.get().strip() or '127.0.0.1'
        try:
            port = int(mcp_port_var.get())
        except (TypeError, ValueError):
            port = 9032
        url = f"http://{host}:{port}/phonemes"
        # Test with a simple English and a multilingual string
        text_to_test = "Hello world. これは日本語です。"
        payload = {"text": text_to_test, "language": "Auto-Detect"}
        try:
            r = requests.post(url, json=payload, timeout=5.0)
            if r.status_code == 200:
                data = r.json()
                append_mcp_log(f"[GUI] MCP /phonemes OK. Segments: {len(data.get('segments', []))}")
                # Pretty print the JSON to a message box
                pretty_json = json.dumps(data, indent=2, ensure_ascii=False)
                # Show in a new window with a text widget to allow scrolling
                result_window = tk.Toplevel(window)
                result_window.title("Phoneme Result")
                result_text = tk.Text(result_window, wrap=tk.WORD, height=20, width=80, bg=entry_bg, fg=theme_fg, insertbackground=theme_fg)
                result_text.pack(padx=10, pady=10, fill="both", expand=True)
                result_text.insert(tk.END, pretty_json)
                result_text.configure(state="disabled")
            else:
                append_mcp_log(f"[GUI] MCP /phonemes failed ({r.status_code}): {r.text}")
                messagebox.showwarning("MCP Test Phonemes", f"Failed: {r.status_code}\n{r.text}")
        except Exception as e:
            append_mcp_log(f"[GUI] MCP /phonemes ERROR: {e}")
            messagebox.showerror("MCP Test Phonemes", str(e))

    ttk.Button(mcp_frame, text="Test /speak_batch", command=mcp_test_speak_batch).grid(row=8, column=0, sticky="ew", padx=5, pady=5)
    ttk.Button(mcp_frame, text="Test /phonemes", command=mcp_test_phonemes).grid(row=8, column=1, sticky="ew", padx=5, pady=5)

    return SimpleNamespace(auto_start_var=mcp_auto_start_var, host_var=mcp_host_var, port_var=mcp_port_var)

def build_hardware_tab(tab, window, *, kokoro_execution_provider_var, piper_execution_provider_var,
                       whisper_execution_provider_var, whisper_model_var, whisper_language_var,
                       whisper_vad_var, whisper_vad_threshold_var, whisper_temp_inc_var, stt_engine_var):
    # --- Hardware Tab ---
    hardware_frame = ttk.LabelFrame(tab, text="Execution Providers", padding="10")
    hardware_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    hardware_frame.columnconfigure(1, weight=1)
    ttk.Label(hardware_frame, text="Kokoro TTS:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(hardware_frame, kokoro_execution_provider_var, kokoro_execution_provider_var.get(), "CPU", "CUDA").grid(row=0, column=1, sticky="ew", padx=5)
    
    ttk.Label(hardware_frame, text="Piper TTS:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(hardware_frame, piper_execution_provider_var, piper_execution_provider_var.get(), "CPU", "CUDA", "Tensorrt").grid(row=1, column=1, sticky="ew", padx=5)
    
    ttk.Label(hardware_frame, text="Whisper:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(hardware_frame, whisper_execution_provider_var, whisper_execution_provider_var.get(), "CPU", "GPU").grid(row=2, column=1, sticky="ew", padx=5)

    # Whisper model/language: model options come from the actual ggml files
    # present in models/whisper (ggml-<name>.bin -> <name>).
    _whisper_models_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "whisper")
    try:
        whisper_model_options = sorted(
            fn[5:-4] for fn in os.listdir(_whisper_models_dir)
            if fn.startswith("ggml-") and fn.endswith(".bin")
        )
    except OSError:
        whisper_model_options = []
    if whisper_model_var.get() not in whisper_model_options:
        whisper_model_options = ([whisper_model_var.get()] if whisper_model_var.get() else []) + whisper_model_options
    if not whisper_model_options:
        whisper_model_options = ["base"]
    ttk.Label(hardware_frame, text="Whisper Model:").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    whisper_model_menu = ttk.OptionMenu(hardware_frame, whisper_model_var, whisper_model_var.get() or whisper_model_options[0], *whisper_model_options)
    whisper_model_menu.grid(row=3, column=1, sticky="ew", padx=5)
    _selected_whisper_file = os.path.join(_whisper_models_dir, f"ggml-{whisper_model_var.get()}.bin")
    whisper_missing_label = None
    if whisper_model_var.get() and not os.path.exists(_selected_whisper_file):
        whisper_missing_label = ttk.Label(hardware_frame, text=f"Model file not found: ggml-{whisper_model_var.get()}.bin — download below or see README Setup.")
        whisper_missing_label.grid(row=9, column=0, columnspan=2, sticky="w", padx=5, pady=2)

    ttk.Label(hardware_frame, text="Whisper Language:").grid(row=4, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(hardware_frame, whisper_language_var, whisper_language_var.get() or "en", "en", "auto", "es", "fr", "de", "it", "pt", "ru", "ja", "zh", "ko", "ar", "hi", "nl", "pl", "tr", "uk", "vi").grid(row=4, column=1, sticky="ew", padx=5)
    ttk.Checkbutton(hardware_frame, text="Whisper VAD (Silero — skips non-speech, can clip quiet speech)", variable=whisper_vad_var).grid(row=5, column=0, columnspan=2, sticky="w", padx=5, pady=2)
    ttk.Label(hardware_frame, text="VAD Threshold (0.0-1.0):").grid(row=6, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(hardware_frame, textvariable=whisper_vad_threshold_var, width=10).grid(row=6, column=1, sticky="w", padx=5)
    ttk.Label(hardware_frame, text="Temp Increment (blank = default):").grid(row=7, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(hardware_frame, textvariable=whisper_temp_inc_var, width=10).grid(row=7, column=1, sticky="w", padx=5)
    ttk.Label(hardware_frame, text="STT Engine:").grid(row=8, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(hardware_frame, stt_engine_var, stt_engine_var.get() or "whisper", "whisper", "parakeet").grid(row=8, column=1, sticky="ew", padx=5)

    # --- Model downloads (first-run setup; packaged builds bundle these) ---
    import threading as _threading
    from core import model_downloads as _md

    _dl_status_var = tk.StringVar(window, value="")
    _dl_busy = [False]

    def _start_download(kind, button):
        if _dl_busy[0]:
            return
        _dl_busy[0] = True
        _orig_text = button.cget("text")
        button.configure(state="disabled", text="Downloading...")

        def _progress(done, total):
            def _show():
                if total:
                    _dl_status_var.set(f"Downloading... {done // (1024*1024)} / {total // (1024*1024)} MB")
                else:
                    _dl_status_var.set(f"Downloading... {done // (1024*1024)} MB")
            window.after(0, _show)

        def _worker():
            try:
                if kind == "whisper":
                    result = _md.download_whisper_model(whisper_model_var.get() or "small", _progress)
                elif kind == "silero":
                    result = _md.download_silero_vad(_progress)
                elif kind == "parakeet":
                    result = _md.download_parakeet(_progress)
                elif kind == "reuse":
                    _md.download_speech_cpp(_progress)
                    result = _md.download_reuse(_progress)
                else:
                    result = kind
                message = f"Done: {os.path.basename(str(result))}"
            except Exception as e:
                message = f"Download failed: {e}"

            def _done():
                _dl_busy[0] = False
                button.configure(state="normal", text=_orig_text)
                _dl_status_var.set(message)
                if kind == "whisper":
                    # Refresh the model dropdown now that the file exists.
                    try:
                        _opts = sorted(fn[5:-4] for fn in os.listdir(_whisper_models_dir)
                                       if fn.startswith("ggml-") and fn.endswith(".bin"))
                        _menu = whisper_model_menu["menu"]
                        _menu.delete(0, "end")
                        for _opt in _opts:
                            _menu.add_command(label=_opt, command=lambda v=_opt: whisper_model_var.set(v))
                    except Exception:
                        pass
                    if whisper_missing_label is not None:
                        try:
                            whisper_missing_label.destroy()
                        except Exception:
                            pass
            window.after(0, _done)

        _threading.Thread(target=_worker, daemon=True).start()

    ttk.Label(hardware_frame, text="Whisper model:").grid(row=10, column=0, sticky="w", padx=5, pady=2)
    _dl_whisper_btn = ttk.Button(hardware_frame, text="Download selected model")
    _dl_whisper_btn.configure(command=lambda: _start_download("whisper", _dl_whisper_btn))
    _dl_whisper_btn.grid(row=10, column=1, sticky="w", padx=5)
    ttk.Label(hardware_frame, text="Silero VAD (1 MB):").grid(row=11, column=0, sticky="w", padx=5, pady=2)
    _dl_silero_btn = ttk.Button(hardware_frame, text="Download")
    _dl_silero_btn.configure(command=lambda: _start_download("silero", _dl_silero_btn))
    _dl_silero_btn.grid(row=11, column=1, sticky="w", padx=5)
    ttk.Label(hardware_frame, text="Parakeet STT (668 MB):").grid(row=12, column=0, sticky="w", padx=5, pady=2)
    _dl_parakeet_btn = ttk.Button(hardware_frame, text="Download")
    _dl_parakeet_btn.configure(command=lambda: _start_download("parakeet", _dl_parakeet_btn))
    _dl_parakeet_btn.grid(row=12, column=1, sticky="w", padx=5)
    ttk.Label(hardware_frame, text="RE-USE cleanup (speech.cpp + 38 MB):").grid(row=13, column=0, sticky="w", padx=5, pady=2)
    _dl_reuse_btn = ttk.Button(hardware_frame, text="Download")
    _dl_reuse_btn.configure(command=lambda: _start_download("reuse", _dl_reuse_btn))
    _dl_reuse_btn.grid(row=13, column=1, sticky="w", padx=5)
    ttk.Label(hardware_frame, textvariable=_dl_status_var).grid(row=14, column=0, columnspan=2, sticky="w", padx=5, pady=2)


def build_neutts_tab(tab, window, *, neutts_enabled_var, neutts_voice_var, neutts_hf_token_var,
                     neutts_language_var, get_selected_device_index):
    """NeuTTS Mini 1 tab: native GGUF CPU engine (no torch, no ONNX needed).

    Model files are gated on Hugging Face (NeuTTS Open License 1.1): accept
    the terms with your account, enter the read token, then download.
    """
    from core.tts import test_neutts_voice
    from core.neutts_engine import (
        BUILTIN_SPEAKERS, neutts_engine_ready, neutts_models_ready,
        list_custom_voices,
    )

    frame = ttk.LabelFrame(tab, text="NeuTTS Mini 1 Settings (tiny CPU TTS, ~80 MB)", padding="10")
    frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(frame, text="Use as active TTS engine", variable=neutts_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)

    def _all_voice_options():
        customs = [v for v in list_custom_voices() if v not in BUILTIN_SPEAKERS]
        options = list(BUILTIN_SPEAKERS) + customs
        if neutts_voice_var.get() and neutts_voice_var.get() not in options:
            options = [neutts_voice_var.get()] + options
        return options

    ttk.Label(frame, text="Voice:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    voice_option_menu = ttk.OptionMenu(frame, neutts_voice_var, neutts_voice_var.get() or "amelia", *_all_voice_options())
    voice_option_menu.grid(row=1, column=1, sticky="ew", padx=5)

    def _refresh_voice_options(select=None):
        options = _all_voice_options()
        menu = voice_option_menu["menu"]
        menu.delete(0, "end")
        for opt in options:
            menu.add_command(label=opt, command=lambda v=opt: neutts_voice_var.set(v))
        if select and select in options:
            neutts_voice_var.set(select)
        elif neutts_voice_var.get() not in options:
            neutts_voice_var.set(options[0])

    def _delete_voice():
        selected = neutts_voice_var.get().strip()
        if not selected:
            return
        if selected in BUILTIN_SPEAKERS:
            status_var.set(f"'{selected}' is a builtin voice and cannot be deleted.")
            return
        if not messagebox.askyesno(
            "Delete voice?",
            f"Delete custom voice '{selected}'? This removes its files from models\\neutts_voices\\.",
        ):
            return
        try:
            from core.neutts_engine import delete_voice
            delete_voice(selected)
        except Exception as e:
            status_var.set(f"Delete failed: {e}")
            return
        _refresh_voice_options(select="amelia")
        status_var.set(f"Deleted custom voice '{selected}'.")

    def _delete_voice_btn():
        _delete_voice()

    ttk.Button(frame, text="Delete custom voice", command=_delete_voice_btn).grid(row=1, column=2, sticky="w", padx=5)

    ttk.Label(frame, text="Language:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.OptionMenu(frame, neutts_language_var, neutts_language_var.get() or "en",
                   "en", "en-GB", "de", "es", "fr", "it", "pt", "ko", "zh", "ja").grid(row=2, column=1, sticky="ew", padx=5)

    ttk.Label(frame, text="HF Token (gated model):").grid(row=3, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(frame, textvariable=neutts_hf_token_var, show="*").grid(row=3, column=1, sticky="ew", padx=5)
    ttk.Label(frame, text="First accept the licence at huggingface.co/neuphonic/neutts-mini-1 with your account (401 = not yet accepted), then paste a read token.").grid(row=4, column=0, columnspan=3, sticky="w", padx=5, pady=2)

    if neutts_engine_ready() and neutts_models_ready():
        _env_initial = "Engine + model: ready (native GGUF CPU, no torch)"
    elif neutts_engine_ready():
        _env_initial = "Engine ready; model not downloaded yet"
    else:
        _env_initial = "Engine not installed (pip install neutts)"
    status_var = tk.StringVar(window, value=_env_initial)
    ttk.Label(frame, textvariable=status_var).grid(row=5, column=0, columnspan=3, sticky="w", padx=5, pady=2)

    def _download(include_encoder):
        btn.configure(state="disabled", text="Downloading...")
        def _progress(done, total):
            def _show():
                if total:
                    status_var.set(f"Downloading NeuTTS Mini 1... {done // (1024*1024)} MB")
            window.after(0, _show)
        def _worker():
            try:
                from core.neutts_engine import download_neutts_models
                download_neutts_models(_progress, hf_token=neutts_hf_token_var.get().strip(),
                                       include_encoder=include_encoder)
                message = ("Model + encoder: ready" if include_encoder
                           else "Model: ready (download the encoder only to clone voices)")
            except Exception as e:
                message = f"Download failed: {e}"
            def _done():
                btn.configure(state="normal", text="Download NeuTTS Mini 1 (~80 MB)")
                status_var.set(message)
            window.after(0, _done)
        threading.Thread(target=_worker, daemon=True).start()

    btn = ttk.Button(frame, text="Download NeuTTS Mini 1 (~80 MB)", command=lambda: _download(False))
    btn.grid(row=6, column=1, sticky="w", padx=5, pady=5)
    ttk.Button(frame, text="Download cloning encoder (~50 MB)", command=lambda: _download(True)).grid(row=6, column=2, sticky="w", padx=5, pady=5)

    # --- Create a cloned voice (needs a .wav + its exact transcript) ---
    ttk.Label(frame, text="Clone from sample (.wav + transcript):").grid(row=7, column=0, sticky="w", padx=5, pady=(8, 2))
    sample_var = tk.StringVar(window, value="")
    ttk.Entry(frame, textvariable=sample_var).grid(row=7, column=1, sticky="ew", padx=5, pady=(8, 2))
    ttk.Label(frame, text="Transcript (exact words):").grid(row=8, column=0, sticky="w", padx=5, pady=2)
    transcript_var = tk.StringVar(window, value="")
    ttk.Entry(frame, textvariable=transcript_var).grid(row=8, column=1, sticky="ew", padx=5, pady=2)
    ttk.Label(frame, text="New voice name:").grid(row=9, column=0, sticky="w", padx=5, pady=2)
    clone_name_var = tk.StringVar(window, value="")
    ttk.Entry(frame, textvariable=clone_name_var).grid(row=9, column=1, sticky="ew", padx=5, pady=2)
    clone_status_var = tk.StringVar(window, value="Use 5-8 seconds of clean speech and type exactly what is said. Needs the cloning encoder above.")

    def _browse_sample():
        chosen = filedialog.askopenfilename(
            title="Pick a voice sample",
            filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg"), ("WAV", "*.wav"), ("All files", "*.*")],
        )
        if chosen:
            sample_var.set(chosen)
            if not clone_name_var.get().strip():
                clone_name_var.set(os.path.splitext(os.path.basename(chosen))[0])

    def _run_clone():
        from core.neutts_engine import create_voice_embedding, normalize_neutts_voice_name, neutts_voices_dir
        sample = sample_var.get().strip()
        transcript = transcript_var.get().strip()
        if not sample:
            clone_status_var.set("Pick an audio sample first (Browse...).")
            return
        if not transcript:
            clone_status_var.set("Type the transcript: NeuTTS cloning needs the exact words said.")
            return
        name = clone_name_var.get().strip() or os.path.splitext(os.path.basename(sample))[0]
        try:
            normalized = normalize_neutts_voice_name(name)
        except ValueError as e:
            clone_status_var.set(str(e))
            return
        dest = os.path.join(neutts_voices_dir(), normalized + ".mtv")
        if os.path.exists(dest) and not messagebox.askyesno(
            "Overwrite voice?", f"A voice named '{normalized}' already exists. Overwrite it?"
        ):
            return
        create_btn.configure(state="disabled", text="Cloning...")
        clone_status_var.set(f"Cloning '{normalized}' (encoding voice)...")

        def _worker():
            try:
                create_voice_embedding(
                    sample, name, transcript,
                    hf_token=neutts_hf_token_var.get().strip(),
                    language=neutts_language_var.get() or "en",
                    overwrite=True,
                )
                message = f"Created voice '{normalized}' — selected in the Voice dropdown."
            except Exception as e:
                message = f"Clone failed: {e}"

            def _done():
                create_btn.configure(state="normal", text="Create embedding")
                clone_status_var.set(message)
                if message.startswith("Created voice"):
                    _refresh_voice_options(select=normalized)
            window.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    btn_row = ttk.Frame(frame)
    btn_row.grid(row=10, column=1, sticky="w", padx=5, pady=2)
    ttk.Button(btn_row, text="Browse...", command=_browse_sample).pack(side="left", padx=(0, 5))
    create_btn = ttk.Button(btn_row, text="Create embedding", command=_run_clone)
    create_btn.pack(side="left")
    ttk.Label(frame, textvariable=clone_status_var).grid(row=11, column=0, columnspan=3, sticky="w", padx=5, pady=2)

    test_frame = ttk.LabelFrame(tab, text="Test NeuTTS Voice", padding="10")
    test_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    test_frame.columnconfigure(0, weight=1)
    neutts_test_text_var = tk.StringVar(window, value="This is a NeuTTS Mini 1 test.")
    ttk.Entry(test_frame, textvariable=neutts_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)

    def _run_test():
        orig_text = neutts_test_button.cget("text")
        neutts_test_button.configure(state="disabled", text="Testing...")
        neutts_test_status_var.set(f"Testing '{neutts_voice_var.get()}'...")
        def _restore():
            def _done():
                neutts_test_button.configure(state="normal", text=orig_text)
                neutts_test_status_var.set(f"Test finished ('{neutts_voice_var.get()}'). If you heard nothing, check the log: ~/.VibeType/logs/vibetype.log")
            window.after(0, _done)
        test_neutts_voice(
            neutts_test_text_var.get(),
            {'voice': neutts_voice_var.get(), 'hf_token': neutts_hf_token_var.get().strip(),
             'language': neutts_language_var.get()},
            device_index=get_selected_device_index(),
            on_done=_restore,
        )

    neutts_test_button = ttk.Button(test_frame, text="Test Voice", command=_run_test)
    neutts_test_button.grid(row=0, column=1, padx=5, pady=5)
    neutts_test_status_var = tk.StringVar(window, value="")
    ttk.Label(test_frame, textvariable=neutts_test_status_var).grid(
        row=1, column=0, columnspan=2, sticky="w", padx=5, pady=2)
    ttk.Label(test_frame, text="Note: first synth loads the native engine (~1-3 s); after that, first audio is tens of milliseconds. Long text is split at sentences (engine caps ~30 s/call).").grid(
        row=2, column=0, columnspan=2, sticky="w", padx=5, pady=2)


def build_pocket_tab(tab, window, *, pocket_enabled_var, pocket_voice_var, pocket_hf_token_var,
                     pocket_streaming_var=None, get_selected_device_index):
    """Pocket TTS tab: ONNX bundle (preferred, in-process) with .venv_pocket worker fallback."""
    from core.tts import test_pocket_voice
    from core.pocket_engine import ensure_pocket_environment, pocket_environment_ready

    frame = ttk.LabelFrame(tab, text="Pocket TTS Settings (CPU voice cloning)", padding="10")
    frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
    frame.columnconfigure(1, weight=1)
    ttk.Checkbutton(frame, text="Use as active TTS engine", variable=pocket_enabled_var).grid(row=0, column=0, columnspan=2, sticky="w", padx=5)

    # Voice choices: builtins + custom embeddings/prompts in models/pocket_voices/
    _builtin_voices = ["alba", "marius", "javert", "jean", "fantine", "cosette", "eponine", "azelma"]
    _custom_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "pocket_voices")

    def _scan_custom_voices():
        names = []
        try:
            for _fn in sorted(os.listdir(_custom_dir)):
                if _fn.endswith((".safetensors", ".wav")):
                    names.append(os.path.splitext(_fn)[0])
        except OSError:
            pass
        return names

    def _all_voice_options():
        customs = [v for v in _scan_custom_voices() if v not in _builtin_voices]
        options = _builtin_voices + customs
        if pocket_voice_var.get() and pocket_voice_var.get() not in options:
            options = [pocket_voice_var.get()] + options
        return options

    _voice_options = _all_voice_options()
    ttk.Label(frame, text="Voice:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
    voice_option_menu = ttk.OptionMenu(frame, pocket_voice_var, pocket_voice_var.get() or "alba", *_voice_options)
    voice_option_menu.grid(row=1, column=1, sticky="ew", padx=5)

    def _refresh_voice_options(select=None):
        """Re-scan models/pocket_voices and rebuild the Voice dropdown."""
        options = _all_voice_options()
        menu = voice_option_menu["menu"]
        menu.delete(0, "end")
        for opt in options:
            menu.add_command(label=opt, command=lambda v=opt: pocket_voice_var.set(v))
        if select and select in options:
            pocket_voice_var.set(select)
        elif pocket_voice_var.get() not in options:
            pocket_voice_var.set(options[0])

    ttk.Label(frame, text="HF Token (other builtins + fallback only):").grid(row=2, column=0, sticky="w", padx=5, pady=2)
    ttk.Entry(frame, textvariable=pocket_hf_token_var, show="*").grid(row=2, column=1, sticky="ew", padx=5)
    ttk.Label(frame, text="ONNX alba + cloned voices need no token. This only unlocks the other builtin voices (gated kyutai repo) and the torch fallback worker.").grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=2)

    from core.pocket_onnx_engine import pocket_onnx_available as _pocket_onnx_available
    if _pocket_onnx_available():
        _env_initial = "ONNX bundle: ready (no venv needed)"
    elif pocket_environment_ready():
        _env_initial = "Environment: ready (.venv_pocket)"
    else:
        _env_initial = "Environment: not installed"
    env_status_var = tk.StringVar(window, value=_env_initial)
    ttk.Label(frame, textvariable=env_status_var).grid(row=4, column=0, sticky="w", padx=5, pady=2)

    def _install_env():
        btn.configure(state="disabled", text="Installing...")
        def _progress(message):
            window.after(0, lambda m=message: env_status_var.set(m))
        def _worker():
            try:
                ensure_pocket_environment(progress_cb=_progress)
                message = "Environment: ready (.venv_pocket)"
            except Exception as e:
                message = f"Install failed: {e}"
            def _done():
                btn.configure(state="normal", text="Install fallback torch environment (.venv_pocket)")
                env_status_var.set(message)
            window.after(0, _done)
        threading.Thread(target=_worker, daemon=True).start()

    btn = ttk.Button(frame, text="Install fallback torch environment (.venv_pocket)", command=_install_env)
    btn.grid(row=4, column=1, sticky="w", padx=5, pady=5)

    def _download_onnx_bundle():
        _dl_btn.configure(state="disabled", text="Downloading...")
        def _progress(done, total):
            def _show():
                if total:
                    env_status_var.set(f"Downloading ONNX bundle... {done // (1024*1024)} / {total // (1024*1024)} MB")
            window.after(0, _show)
        def _worker():
            try:
                from core.model_downloads import download_pocket_onnx_bundle
                download_pocket_onnx_bundle(_progress, hf_token=pocket_hf_token_var.get().strip())
                message = "ONNX bundle: ready (no venv needed)"
            except Exception as e:
                message = f"ONNX download failed: {e}"
            def _done():
                _dl_btn.configure(state="normal", text="Download ONNX bundle")
                env_status_var.set(message)
            window.after(0, _done)
        threading.Thread(target=_worker, daemon=True).start()

    ttk.Label(frame, text="ONNX bundle (~165 MB, no venv/token):").grid(row=5, column=0, sticky="w", padx=5, pady=2)
    _dl_btn = ttk.Button(frame, text="Download ONNX bundle", command=_download_onnx_bundle)
    _dl_btn.grid(row=5, column=1, sticky="w", padx=5)

    # --- Create a cloned voice embedding from an audio sample ---
    ttk.Label(frame, text="Create voice from sample (.wav):").grid(row=6, column=0, sticky="w", padx=5, pady=(8, 2))
    sample_var = tk.StringVar(window, value="")
    ttk.Entry(frame, textvariable=sample_var).grid(row=6, column=1, sticky="ew", padx=5, pady=(8, 2))
    ttk.Label(frame, text="Voice name:").grid(row=7, column=0, sticky="w", padx=5, pady=2)
    voice_name_var = tk.StringVar(window, value="")
    ttk.Entry(frame, textvariable=voice_name_var).grid(row=7, column=1, sticky="ew", padx=5, pady=2)
    create_status_var = tk.StringVar(window, value="Use 10+ seconds of clear speech for a good match — 3-4s clips clone poorly. The new voice appears in the Voice dropdown above.")

    def _browse_sample():
        chosen = filedialog.askopenfilename(
            title="Pick a voice sample",
            filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg"), ("WAV", "*.wav"), ("All files", "*.*")],
        )
        if chosen:
            sample_var.set(chosen)
            if not voice_name_var.get().strip():
                voice_name_var.set(os.path.splitext(os.path.basename(chosen))[0])

    def _run_create_embedding():
        from core.pocket_onnx_engine import create_voice_embedding, normalize_voice_name, pocket_voices_dir
        sample = sample_var.get().strip()
        if not sample:
            create_status_var.set("Pick an audio sample first (Browse...).")
            return
        name = voice_name_var.get().strip() or os.path.splitext(os.path.basename(sample))[0]
        try:
            normalized = normalize_voice_name(name)
        except ValueError as e:
            create_status_var.set(str(e))
            return
        dest = os.path.join(pocket_voices_dir(), normalized + ".safetensors")
        if os.path.exists(dest) and not messagebox.askyesno(
            "Overwrite voice?", f"A voice named '{normalized}' already exists. Overwrite it?"
        ):
            return
        create_btn.configure(state="disabled", text="Creating...")
        create_status_var.set(f"Creating '{normalized}' from sample (encoding audio)...")

        def _worker():
            try:
                create_voice_embedding(
                    sample, name,
                    hf_token=pocket_hf_token_var.get().strip(),
                    overwrite=True,  # overwrite confirmed above when the file existed
                )
                message = f"Created voice '{normalized}' — selected in the Voice dropdown. Use Test Voice below."
            except Exception as e:
                message = f"Create failed: {e}"

            def _done():
                create_btn.configure(state="normal", text="Create embedding")
                create_status_var.set(message)
                if message.startswith("Created voice"):
                    _refresh_voice_options(select=normalized)
            window.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_delete_voice():
        selected = pocket_voice_var.get().strip()
        if not selected:
            return
        if selected in _builtin_voices:
            create_status_var.set(f"'{selected}' is a builtin voice and cannot be deleted.")
            return
        if not messagebox.askyesno(
            "Delete voice?",
            f"Delete custom voice '{selected}'? This removes its file from models\\pocket_voices\\.",
        ):
            return
        try:
            from core.pocket_onnx_engine import delete_voice_embedding
            delete_voice_embedding(selected)
        except Exception as e:
            create_status_var.set(f"Delete failed: {e}")
            return
        _refresh_voice_options(select="alba")
        create_status_var.set(f"Deleted custom voice '{selected}'.")

    btn_row = ttk.Frame(frame)
    btn_row.grid(row=8, column=1, sticky="w", padx=5, pady=2)
    ttk.Button(btn_row, text="Browse...", command=_browse_sample).pack(side="left", padx=(0, 5))
    create_btn = ttk.Button(btn_row, text="Create embedding", command=_run_create_embedding)
    create_btn.pack(side="left", padx=(0, 5))
    ttk.Button(btn_row, text="Delete custom voice", command=_run_delete_voice).pack(side="left")
    ttk.Label(frame, textvariable=create_status_var).grid(row=9, column=0, columnspan=2, sticky="w", padx=5, pady=2)
    if pocket_streaming_var is not None:
        ttk.Checkbutton(frame, text="Stream chunks (fastest first sound; may glitch — off = smooth sentence-grouped playback)", variable=pocket_streaming_var).grid(row=10, column=0, columnspan=2, sticky="w", padx=5, pady=(6, 2))

    test_frame = ttk.LabelFrame(tab, text="Test Pocket TTS Voice", padding="10")
    test_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
    test_frame.columnconfigure(0, weight=1)
    pocket_test_text_var = tk.StringVar(window, value="This is a Pocket TTS voice cloning test.")
    ttk.Entry(test_frame, textvariable=pocket_test_text_var).grid(row=0, column=0, sticky="ew", padx=5, pady=5)

    def _run_pocket_test():
        orig_text = pocket_test_button.cget("text")
        pocket_test_button.configure(state="disabled", text="Testing...")
        def _restore():
            window.after(0, lambda: pocket_test_button.configure(state="normal", text=orig_text))
        test_pocket_voice(
            pocket_test_text_var.get(),
            {'voice': pocket_voice_var.get(), 'hf_token': pocket_hf_token_var.get().strip()},
            device_index=get_selected_device_index(),
            on_done=_restore,
        )

    pocket_test_button = ttk.Button(test_frame, text="Test Voice", command=_run_pocket_test)
    pocket_test_button.grid(row=0, column=1, padx=5, pady=5)
    ttk.Label(test_frame, text="Note: ONNX streams audio chunk-by-chunk (first sound in <1 s once loaded). Create cloned voices from a sample above, or drop .safetensors/.wav files into models\\pocket_voices\\ — they appear in the Voice dropdown.").grid(
        row=1, column=0, columnspan=2, sticky="w", padx=5, pady=2)


