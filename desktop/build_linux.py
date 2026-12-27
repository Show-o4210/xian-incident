"""Build the self-contained Linux app (PyInstaller one-dir). Run with the project interpreter."""
from pathlib import Path
import platform
import subprocess
import sys

root = Path(__file__).resolve().parent.parent
if not sys.platform.startswith('linux'):
    raise SystemExit('build_linux.py 只能在 Linux 上运行')
if platform.machine().lower() not in ('x86_64', 'amd64'):
    raise SystemExit(f'未适配的架构: {platform.machine()}（仅 x86_64）')

subprocess.run([
    sys.executable, '-m', 'PyInstaller', '--windowed', '--onedir', '--noupx', '--noconfirm',
    '--name', 'xian-incident', '--specpath', 'build', '--log-level', 'WARN',
    '--collect-data', 'pypinyin',
    '--add-data', f'{root / "desktop" / "assets"}:assets',
    '--add-data', f'{root / "desktop" / "tessdata"}:tessdata',
    '--hidden-import', 'jeepney',
    '--hidden-import', 'jeepney.io.blocking',
    '--exclude-module', 'numpy', '--exclude-module', 'matplotlib',
    '--exclude-module', 'IPython', '--exclude-module', 'tkinter',
    '--exclude-module', 'pytest',
    'desktop/main.py',
], cwd=root, check=True)
