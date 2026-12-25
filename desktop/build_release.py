"""Run with the project interpreter and PyInstaller 6.21.0 on Windows x64 or Apple Silicon."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
platform_args = (['--target-arch', 'arm64', '--osx-bundle-identifier', 'org.xianincident.monitor']
                 if sys.platform == 'darwin' else
                 ['--hidden-import', 'winrt.windows.foundation',
                  '--hidden-import', 'winrt.windows.foundation.collections'])
subprocess.run([
    sys.executable, '-m', 'PyInstaller', '--windowed', '--onedir', '--noupx',
    '--name', '西安事变', '--specpath', 'build', '--log-level', 'WARN',
    '--collect-data', 'pypinyin', *platform_args,
    '--exclude-module', 'numpy', '--exclude-module', 'matplotlib',
    '--exclude-module', 'IPython', '--exclude-module', 'tkinter',
    '--exclude-module', 'pytest', 'desktop/main.py',
], cwd=root, check=True)
