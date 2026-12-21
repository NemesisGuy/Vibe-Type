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
from tkinter import ttk, messagebox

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


