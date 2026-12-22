# gui/tray_app.py

import os
import sys
import atexit
import subprocess
import time
from tkinter import messagebox
import pystray
from pystray import MenuItem as item
from PIL import Image, ImageDraw
import threading
import tkinter as tk
import queue
import webbrowser

# Import from core
from core.config_manager import load_config, save_config
import gui.settings_window
from gui.status_overlay import StatusOverlay
from core import app_state as _app_state
from core.app_state import register_status_callback, register_command_queue, start_mcp, stop_mcp, interrupt_speech, toggle_dictation, is_mcp_running
from core.api_manager import start_api_server, stop_api_server, is_api_running as _api_is_running
import gui.theme_manager
from core.audio_capture import get_input_device_details, resolve_input_device_index
from core.tts import get_output_device_details, resolve_output_device_index

class TrayApplication:
    """Manages the system tray icon and application lifecycle in a stable, multi-threaded way."""
    def __init__(self, root: tk.Tk):
        # This class now accepts a pre-configured root window.
        self.root = root
        self.command_queue = queue.Queue()
        self.settings_window = None
        self.tray_icon = None  # Assigned in the tray thread; callbacks may fire before that
        self.status_overlay = StatusOverlay(self.root) # Create the overlay window

        # --- State Management ---
        self.status_lock = threading.Lock()
        self.status = "VibeType - Idle"
        self._device_cache = {"ts": 0.0, "inputs": [], "outputs": []}
        self._server_status_cache = {"ts": 0.0, "text": "Servers: …"}
        self._load_state_from_config()

        # --- Icon Management ---
        self.status_icons = {
            "Idle": self._create_image(64, 64, 'black', 'white'),
            "Listening": self._create_image(64, 64, 'blue', 'white'),
            "Transcribing": self._create_image(64, 64, 'yellow', 'black'),
            "AI Processing": self._create_image(64, 64, 'purple', 'white'),
            "AI Processing Clipboard": self._create_image(64, 64, 'purple', 'white'),
            "Speaking": self._create_image(64, 64, 'green', 'white'),
        }

        # Register callbacks after core components are initialized.
        register_status_callback(self._update_status_and_overlay) # Use the new combined callback
        register_command_queue(self.command_queue)
        # Last-resort child cleanup on interpreter shutdown (Ctrl+C, sys.exit).
        # Tray Exit/Restart already stop children explicitly; this covers the rest.
        atexit.register(self._stop_child_services)
        self._warm_pocket_onnx()

    def _warm_pocket_onnx(self):
        """Pre-load the Pocket TTS ONNX runtime in the background when it is
        the active engine, so the first-ever utterance has no model-load delay."""
        try:
            config = load_config()
            pocket_config = config.get('tts_providers', {}).get('Pocket TTS', {})
            if config.get('active_tts_provider') == 'Pocket TTS' and pocket_config.get('enabled'):
                from core.pocket_onnx_engine import pocket_onnx_available, prepare_pocket_onnx_async
                if pocket_onnx_available():
                    prepare_pocket_onnx_async(hf_token=pocket_config.get('hf_token', ''))
        except Exception:
            pass

    def _load_state_from_config(self):
        config = load_config()
        # The active prompt mode core actually reads (keys match Ollama.prompts).
        self.ai_mode = config.get('active_prompt', 'Chat')
        self.show_overlay = config.get('user_experience', {}).get('show_status_overlay', True)
        self._mic_index = resolve_input_device_index(config)
        self._speaker_index = resolve_output_device_index(config)

    def _devices_cached(self):
        """Input/output device lists, re-enumerated at most every 15 s."""
        now = time.time()
        if now - self._device_cache["ts"] > 15:
            try:
                self._device_cache["inputs"] = get_input_device_details()
            except Exception:
                pass
            try:
                self._device_cache["outputs"] = get_output_device_details()
            except Exception:
                pass
            self._device_cache["ts"] = now
        return self._device_cache["inputs"], self._device_cache["outputs"]

    def _set_mic_device(self, index, name, hostapi):
        config = load_config()
        config['input_device_index'] = index
        config['input_device_name'] = name
        config['input_device_hostapi'] = hostapi
        save_config(config)
        self._mic_index = index
        print(f"Microphone set to {index}: {name} ({hostapi})")
        if self.tray_icon:
            self.tray_icon.update_menu()

    def _set_speaker_device(self, index, name, hostapi):
        config = load_config()
        audio_cfg = config.setdefault('audio', {})
        audio_cfg['output_device_index'] = index
        audio_cfg['output_device_name'] = name
        audio_cfg['output_device_hostapi'] = hostapi
        save_config(config)
        self._speaker_index = index
        print(f"Speaker set to {index}: {name} ({hostapi})")
        if self.tray_icon:
            self.tray_icon.update_menu()

    def _server_status_text(self):
        now = time.time()
        if now - self._server_status_cache["ts"] > 15:
            try:
                api_state = _api_is_running()
            except Exception:
                api_state = "error"
            try:
                mcp_state = "running" if is_mcp_running() else "stopped"
            except Exception:
                mcp_state = "error"
            self._server_status_cache = {"ts": now, "text": f"API: {api_state} · MCP: {mcp_state}"}
        return self._server_status_cache["text"]

    def _create_image(self, width, height, color1, color2):
        image = Image.new("RGB", (width, height), color1)
        dc = ImageDraw.Draw(image)
        dc.rectangle((width // 2, 0, width, height // 2), fill=color2)
        dc.rectangle((0, height // 2, width // 2, height), fill=color2)
        return image

    # --- Methods to be called from the Main (UI) Thread ---

    def _process_queue(self):
        try:
            while not self.command_queue.empty():
                command, args = self.command_queue.get_nowait()
                if hasattr(self, command):
                    getattr(self, command)(*args)
        finally:
            if self.root.winfo_exists():
                self.root.after(100, self._process_queue)

    def _open_settings(self, open_tab=None):
        if self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.deiconify()
            self.settings_window.lift()
            self.settings_window.focus_force()
            return

        try:
            self.settings_window = gui.settings_window.create_settings_window(
                self.root, self._on_settings_saved, on_restart_callback=self._restart, open_tab=open_tab
            )
        except Exception as e:
            # Never leave a grabbed, half-built modal window behind.
            print(f"Failed to open Settings: {e}")
            self.settings_window = None
            try:
                self.root.grab_release()
            except Exception:
                pass
            for child in self.root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    try:
                        child.destroy()
                    except Exception:
                        pass
            messagebox.showerror("Settings", f"Could not open Settings:\n{e}")
            return
        if self.settings_window:
            self.settings_window.deiconify()
            self.settings_window.lift()
            self.settings_window.focus_force()

    def _open_about(self):
        self._open_settings(open_tab="About")

    def _on_settings_saved(self):
        self._load_state_from_config()
        # Live-apply what used to require an app restart: theme, hotkey
        # bindings/enable toggle, and API/MCP service state. All other
        # settings are already read fresh from config on each use.
        try:
            gui.theme_manager.apply_theme(self.root)
        except Exception as e:
            print(f"Applying theme on save failed: {e}")
        try:
            from core.hotkey_handler import restart_hotkey_listener
            restart_hotkey_listener()
        except Exception as e:
            print(f"Restarting hotkey listener on save failed: {e}")
        self._apply_services_on_save()
        if self.tray_icon:
            self.tray_icon.update_menu()

    def _apply_services_on_save(self):
        """Reconcile API/MCP running state with saved config (no app restart)."""
        config = load_config()
        api_cfg = config.get('api', {})
        try:
            if not api_cfg.get('enabled', True):
                if _api_is_running():
                    stop_api_server()
            elif api_cfg.get('auto_start', False) and not _api_is_running():
                start_api_server()
        except Exception as e:
            print(f"Applying API settings on save failed: {e}")
        try:
            if config.get('mcp', {}).get('auto_start') and not is_mcp_running():
                start_mcp()
        except Exception as e:
            print(f"Applying MCP settings on save failed: {e}")

    def _kill_process_tree(self, pid):
        """Kill a child process and its descendants (venv launcher -> base python)."""
        if not pid:
            return
        try:
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                           capture_output=True, timeout=10)
        except Exception as e:
            print(f"Failed to kill child process tree {pid}: {e}")

    def _stop_child_services(self):
        """Stop MCP/API subprocesses so ports 9031/9032 are freed for the next instance."""
        # MCP (subprocess via app_state)
        try:
            mcp_pid = None
            proc = getattr(getattr(_app_state, '_mcp_manager', None), 'proc', None)
            if proc is not None:
                mcp_pid = proc.pid
            stop_mcp()
            self._kill_process_tree(mcp_pid)
        except Exception as e:
            print(f"Error stopping MCP server: {e}")
        # API subprocess started by VibeType.maybe_start_api_server (__main__ global)
        try:
            api_proc = getattr(sys.modules.get('__main__'), '_api_proc', None)
            if api_proc is not None and api_proc.poll() is None:
                self._kill_process_tree(api_proc.pid)
        except Exception as e:
            print(f"Error stopping API server process: {e}")
        # API server started from the Settings tab (daemon multiprocessing child)
        try:
            stop_api_server()
        except Exception as e:
            print(f"Error stopping API server: {e}")

    def _shutdown(self):
        print("Shutdown command received. Stopping services...")
        self._stop_child_services()
        if self.tray_icon:
            self.tray_icon.stop()
        if self.status_overlay:
            self.status_overlay.destroy()
        if self.root.winfo_exists():
            self.root.quit()

    def _restart(self):
        print("Restart command received. Starting new instance...")
        self._stop_child_services()
        time.sleep(1)  # Let the OS release ports 9031/9032

        script = sys.argv[0] if sys.argv else 'VibeType.py'
        if not os.path.isabs(script):
            script = os.path.join(os.getcwd(), script)
        env = os.environ.copy()
        env.setdefault('PYTHONIOENCODING', 'utf-8')
        creationflags = 0
        if os.name == 'nt':
            creationflags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        try:
            new_proc = subprocess.Popen(
                [sys.executable, script] + sys.argv[1:],
                cwd=os.getcwd(), env=env, creationflags=creationflags, close_fds=True,
            )
        except Exception as e:
            print(f"Restart failed to start new instance, staying alive: {e}")
            return
        print(f"Restart: new instance started with PID {new_proc.pid}. Exiting current instance...")
        self._shutdown()

    # --- Methods to be called from the Tray Icon Thread ---

    def _update_status_and_overlay(self, status: str):
        """Updates both the tray icon and the status overlay."""
        with self.status_lock:
            self.status = status
        
        simple_status = status.split(' - ')[-1]
        
        # Update tray icon
        if self.tray_icon:
            new_icon = self.status_icons.get(simple_status, self.status_icons["Idle"])
            self.tray_icon.icon = new_icon
            self.tray_icon.title = self.status
            self.tray_icon.update_menu()

        # Update overlay window
        if self.show_overlay and self.status_overlay:
            # Since this is called from a non-UI thread, we need to schedule the UI update
            self.root.after(0, self.status_overlay.update_status, simple_status)

    def _toggle_overlay(self):
        """Toggles the visibility of the status overlay."""
        self.show_overlay = not self.show_overlay
        config = load_config()
        if 'user_experience' not in config:
            config['user_experience'] = {}
        config['user_experience']['show_status_overlay'] = self.show_overlay
        save_config(config)
        if not self.show_overlay and self.status_overlay:
            self.root.after(0, self.status_overlay.hide)
        if self.tray_icon:
            self.tray_icon.update_menu()

    def _get_menu(self):
        with self.status_lock:
            status_text = self.status

        yield item(status_text, None, enabled=False)
        yield pystray.Menu.SEPARATOR
        yield item('Settings', lambda: self.command_queue.put(('_open_settings', ())))
        yield item('Toggle Dictation', lambda: toggle_dictation(is_ai_dictation=False))
        yield item(
            'AI Mode',
            pystray.Menu(
                item('Chat', lambda: self._set_ai_mode('Chat'), checked=lambda item: self.ai_mode == 'Chat', radio=True),
                item('Explain', lambda: self._set_ai_mode('Explain'), checked=lambda item: self.ai_mode == 'Explain', radio=True),
                item('Summarize', lambda: self._set_ai_mode('Summarize'), checked=lambda item: self.ai_mode == 'Summarize', radio=True),
                item('Correct', lambda: self._set_ai_mode('Correct'), checked=lambda item: self.ai_mode == 'Correct', radio=True)
            )
        )
        _mic_devices, _spk_devices = self._devices_cached()

        def _mic_action(idx, nm, ha):
            return lambda: self._set_mic_device(idx, nm, ha)

        def _spk_action(idx, nm, ha):
            return lambda: self._set_speaker_device(idx, nm, ha)

        def _mic_checked(idx):
            return lambda _item: self._mic_index == idx

        def _spk_checked(idx):
            return lambda _item: self._speaker_index == idx

        yield item(
            'Microphone',
            pystray.Menu(*[
                item(d['name'], _mic_action(d['index'], d['name'], d['hostapi']),
                     checked=_mic_checked(d['index']), radio=True)
                for d in _mic_devices
            ]) if _mic_devices else pystray.Menu(item('(no microphones found)', None, enabled=False))
        )
        yield item(
            'Speaker',
            pystray.Menu(*[
                item(d['name'], _spk_action(d['index'], d['name'], d['hostapi']),
                     checked=_spk_checked(d['index']), radio=True)
                for d in _spk_devices
            ]) if _spk_devices else pystray.Menu(item('(no speakers found)', None, enabled=False))
        )
        yield item(self._server_status_text(), None, enabled=False)
        yield item('Show Status Overlay', self._toggle_overlay, checked=lambda item: self.show_overlay)
        yield pystray.Menu.SEPARATOR
        yield item('Help', lambda: webbrowser.open("https://github.com/NemesisGuy/Vibe-Type"))
        yield item('About', lambda: self.command_queue.put(('_open_about', ())))
        yield item('Stop Speaking', lambda: interrupt_speech())
        yield item('Restart', lambda: self.command_queue.put(('_restart', ())))
        yield item('Exit', lambda: self.command_queue.put(('_shutdown', ())))

    def _set_ai_mode(self, mode_name: str):
        print(f"Setting AI mode to: {mode_name}")
        self.ai_mode = mode_name
        config = load_config()
        config['active_prompt'] = mode_name
        save_config(config)
        if self.tray_icon:
            self.tray_icon.update_menu()

    def _run_tray_icon(self):
        """The target for the tray icon thread."""
        initial_icon = self.status_icons["Idle"]
        self.tray_icon = pystray.Icon(
            "VibeType", initial_icon, "VibeType", menu=self._get_menu(),
            default=item('Settings', lambda: self.command_queue.put(('_open_settings', ()))),
        )
        print("Starting tray icon...")
        self.tray_icon.run()

    def run(self):
        """Starts the application and blocks until exit."""
        tray_thread = threading.Thread(target=self._run_tray_icon, daemon=True)
        tray_thread.start()

        self._process_queue()
        self.root.mainloop()

        print("Application has exited.")
