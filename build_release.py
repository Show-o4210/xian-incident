"""Run with the project interpreter and PyInstaller 6.21.0 on Windows x64."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent
subprocess.run([
    sys.executable, '-m', 'PyInstaller', '--windowed', '--onedir', '--noupx',
    '--name', '西安事变', '--specpath', 'build', '--log-level', 'WARN',
    '--collect-data', 'pypinyin', '--hidden-import', 'winrt.windows.foundation',
    '--hidden-import', 'winrt.windows.foundation.collections',
    '--exclude-module', 'numpy', '--exclude-module', 'matplotlib',
    '--exclude-module', 'IPython', '--exclude-module', 'tkinter',
    '--exclude-module', 'pytest', 'main.py',
], cwd=root, check=True)
