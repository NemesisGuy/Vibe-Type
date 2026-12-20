# gui/settings_helpers.py
"""Small shared helpers extracted from settings_window.py (audit Phase 3)."""
import tkinter as tk
from tkinter import ttk


def add_linked_entry(parent, var, row, column):
    """Entry linked to a Scale-backed DoubleVar: two-way sync, clamped 0..1."""
    string_var = tk.StringVar()
    entry = ttk.Entry(parent, textvariable=string_var, width=5)
    entry.grid(row=row, column=column, sticky="w", padx=5)

    def _update_from_entry(event=None):
        try:
            val = float(string_var.get())
            val = max(0.0, min(1.0, val))
            var.set(round(val, 2))
        except (ValueError, tk.TclError):
            pass  # Ignore invalid entries, will be reset by the trace
        finally:
            string_var.set(f"{var.get():.2f}")

    entry.bind("<Return>", _update_from_entry)
    entry.bind("<FocusOut>", _update_from_entry)

    def _update_entry_from_slider(*args):
        string_var.set(f"{var.get():.2f}")

    _update_entry_from_slider()
    var.trace_add("write", _update_entry_from_slider)
    return entry
