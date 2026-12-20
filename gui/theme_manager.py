# gui/theme_manager.py

import sv_ttk
import tkinter as tk
from core.config_manager import load_config


def _system_is_dark():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            value, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return value == 0
    except Exception:
        return True


def apply_theme(root: tk.Tk):
    """
    Applies the application theme based on the user's configuration.
    The provided tk.Tk() root window will be themed.
    Matches the Settings window: sv_ttk dark/light, System follows Windows.
    """
    config = load_config()
    theme = config.get("theme", "System")

    print(f"Applying theme: {theme}")

    effective = theme
    if effective == "System":
        effective = "Dark" if _system_is_dark() else "Light"

    try:
        sv_ttk.set_theme("dark" if effective == "Dark" else "light")
    except Exception:
        try:
            style = tk.ttk.Style(root)
            style.theme_use('vista' if effective != "Light" else 'default')
        except Exception:
            pass
