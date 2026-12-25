"""Run from the repository root after build_release.py."""
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

archive = Path(os.environ["ARCHIVE"])
mac = sys.platform == "darwin"
assert platform.machine().lower() == ("arm64" if mac else "amd64")
bundle = Path("dist") / ("西安事变.app" if mac else "西安事变")
exe = bundle / ("Contents/MacOS/西安事变" if mac else "西安事变.exe")
if not exe.is_file():
    raise FileNotFoundError(exe)
if os.environ.get("SKIP_ZH_OCR") == "1" and not mac:
    print("::warning::Runner lacks Chinese OCR or YaHei. Packaged Chinese OCR self-test requires a provisioned Windows host.")
else:
    subprocess.run([str(exe), "--self-test"], timeout=90, check=True)
if mac:
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(bundle), str(archive)], check=True)
else:
    shutil.make_archive(str(archive.with_suffix("")), "zip", bundle.parent, bundle.name)
with zipfile.ZipFile(archive, "a") as z:
    z.write("LICENSE")
    z.write("README.md")
# ditto can store UTF-8 paths without the ZIP UTF-8 flag.
with zipfile.ZipFile(archive, metadata_encoding="utf-8" if mac else None) as z:
    assert exe.relative_to("dist").as_posix() in z.namelist()
    assert z.testzip() is None
print(archive, archive.stat().st_size)
