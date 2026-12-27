"""Run from the repository root after build_linux.py: self-test the bundle and tar it up."""
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent.parent
bundle = root / 'dist' / 'xian-incident'
exe = bundle / 'xian-incident'
if not exe.is_file():
    raise FileNotFoundError(exe)

if os.environ.get('SKIP_ZH_OCR') != '1':
    subprocess.run([str(exe), '--self-test'], timeout=90, check=True)

archive = Path(os.environ.get('ARCHIVE', 'dist/Xian-Incident-linux-x86_64.tar.gz'))
if not archive.is_absolute():
    archive = root / archive
archive.parent.mkdir(parents=True, exist_ok=True)
top = 'xian-incident-linux-x86_64'

with tempfile.TemporaryDirectory() as tmp:
    staging = Path(tmp) / top
    (staging / 'desktop' / 'assets').mkdir(parents=True)
    (staging / 'dist').mkdir()
    for name in ('LICENSE', 'README.md'):
        shutil.copy2(root / name, staging / name)
    shutil.copy2(root / 'desktop' / 'tessdata' / 'LICENSE', staging / 'LICENSE-tessdata')
    shutil.copy2(root / 'desktop' / 'install_linux.sh', staging / 'desktop' / 'install_linux.sh')
    shutil.copy2(root / 'desktop' / 'xian-incident.desktop', staging / 'desktop' / 'xian-incident.desktop')
    for icon in (root / 'desktop' / 'assets').glob('xian-incident-*.png'):
        shutil.copy2(icon, staging / 'desktop' / 'assets' / icon.name)
    os.symlink(str(bundle), str(staging / 'dist' / 'xian-incident'))
    with tarfile.open(archive, 'w:gz', dereference=True) as tar:
        tar.add(staging, arcname=top)

with tarfile.open(archive) as tar:
    names = tar.getnames()
assert f'{top}/dist/xian-incident/xian-incident' in names
assert f'{top}/desktop/install_linux.sh' in names
assert f'{top}/LICENSE-tessdata' in names
assert f'{top}/dist/xian-incident/_internal/tessdata/chi_sim.traineddata' in names
print(archive, archive.stat().st_size)
