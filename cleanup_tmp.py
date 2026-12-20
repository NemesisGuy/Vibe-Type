from pathlib import Path
import re

path = Path('tmp_settings_window_ascii.py')
text = path.read_text(encoding='ascii')
text = re.sub(r'(["\"])\s+([^\s])', r'\1\2', text)
path.write_text(text, encoding='ascii')
