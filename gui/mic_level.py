# gui/mic_level.py
"""Live microphone level meter extracted from settings_window.py.

Worker thread streams (rms, peak) levels from core.audio_capture into a
queue; the Tk main thread polls every 50 ms and updates a progress bar with
fast-attack/slow-decay smoothing so the bar rides speech bursts instead of
flickering per audio chunk. Off by default; stop() is safe to call anytime.
"""
import math
import queue
import threading
import tkinter as tk

from core.audio_capture import iter_input_levels


class MicLevelMeter:
    def __init__(self, window, enabled_var, text_var, get_device_index):
        self.window = window
        self.enabled_var = enabled_var
        self.text_var = text_var
        self.get_device_index = get_device_index
        self.progress = None  # set by owner after widget creation
        self.queue = queue.Queue()
        self.stop_event = threading.Event()
        self.thread = None
        self.smooth_db = -60.0

    def _worker(self, device_index):
        try:
            for rms, peak in iter_input_levels(device_index):
                if self.stop_event.is_set():
                    break
                self.queue.put((rms, peak))
        except Exception as e:
            self.queue.put(("error", str(e)))

    def _poll(self):
        try:
            if not self.window.winfo_exists():
                return
        except tk.TclError:
            return
        if not self.enabled_var.get():
            return
        latest = None
        while True:
            try:
                latest = self.queue.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            if latest[0] == "error":
                self.enabled_var.set(False)
                self.text_var.set(f"Level meter error: {latest[1]}")
                if self.progress is not None:
                    self.progress.configure(value=0)
                self.smooth_db = -60.0
                return
            rms, peak = latest
            rms_db = max(-60.0, 20 * math.log10(rms)) if rms > 0 else -60.0
            peak_db = max(-60.0, 20 * math.log10(peak)) if peak > 0 else -60.0
            self.smooth_db = max(rms_db, self.smooth_db - 1.5)
            if self.progress is not None:
                self.progress.configure(value=(self.smooth_db + 60.0) / 60.0 * 100.0)
            self.text_var.set(f"RMS {self.smooth_db:.1f} dBFS    Peak {peak_db:.1f} dBFS")
        if self.enabled_var.get():
            self.window.after(50, self._poll)

    def start(self):
        device_index = self.get_device_index()
        if device_index is None or device_index < 0:
            self.enabled_var.set(False)
            self.text_var.set("Select a microphone first")
            return
        self.stop(reset=False)
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
            except queue.Empty:
                break
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._worker, args=(device_index,), daemon=True)
        self.thread.start()
        self.text_var.set("Listening...")
        self.window.after(50, self._poll)

    def stop(self, reset=True):
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        self.thread = None
        if reset:
            self.smooth_db = -60.0
            try:
                if self.progress is not None:
                    self.progress.configure(value=0)
                self.text_var.set("Level meter off")
            except tk.TclError:
                pass

    def toggle(self):
        if self.enabled_var.get():
            self.start()
        else:
            self.stop()

    def on_device_changed(self, *_args):
        # Restart the meter on the newly selected mic if it is showing.
        if self.enabled_var.get():
            self.start()
