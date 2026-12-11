"""make_manifest.py -- bikin version.json otomatis (versi + sha256) dari file2 lokal.
Jalankan sebelum commit/push (bisa dari root maupun dari dalam folder core):
    python core/make_manifest.py --base https://githubusercontent.com
Kalau ikut rilis exe baru:
    python core/make_manifest.py --base ... --exe core/dist/Auto_Fasih_SM_dev.exe --exe-url https://github.com
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent   # folder core/
ROOT_DIR = CORE_DIR.parent                   # folder root proyek
PLUGINS_DIR = ROOT_DIR / "plugins"           # folder plugins/ (sejajar dengan core/)

ap = argparse.ArgumentParser()
ap.add_argument("--base", required=True, help="URL raw folder repo (tanpa / di akhir)")
ap.add_argument("--main", default=str(CORE_DIR / "Auto_Fasih_SM_dev.py"), help="script main (sumber EXE_VERSION)")
ap.add_argument("--exe", help="Path ke file .exe hasil build")
ap.add_argument("--exe-url", help="URL download release .exe")
ap.add_argument("--out", default=str(ROOT_DIR / "version.json"), help="Path output version.json (default di root)")
a = ap.parse_args()

VER = re.compile(r"^(?:CORE_VERSION|PLUGIN_VERSION|EXE_VERSION)\s*=\s*['\"]([^'\"]+)['\"]", re.M)

def version(path: Path) -> str:
    content = Path(path).read_text(encoding="utf-8")
    m = VER.search(content)
    if not m:
        raise SystemExit(f"Versi tidak ditemukan di {path}")
    return m.group(1)

def sha(path: Path, lf: bool = True) -> str:
    data = Path(path).read_bytes()
    if lf:
        data = data.replace(b"\r\n", b"\n")  # git menyimpan LF; hash harus dari versi LF
    return hashlib.sha256(data).hexdigest()

base_url = a.base.rstrip("/")
out_path = Path(a.out)
core_path = CORE_DIR / "core.py"

old = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}

m = {
    "core": {
        "version": version(core_path),
        "url": f"{base_url}/core/core.py",
        "sha256": sha(core_path)
    },
    "plugins": {}
}

if PLUGINS_DIR.exists():
    for p in sorted(PLUGINS_DIR.glob("*.py")):
        if p.is_file() and not p.name.startswith("_") and not p.name.endswith("_dev.py"):
            m["plugins"][p.name] = {
                "version": version(p),
                "url": f"{base_url}/plugins/{p.name}",
                "sha256": sha(p)
            }
else:
    print(f"Peringatan: Folder plugins tidak ditemukan di {PLUGINS_DIR}")

if a.exe and a.exe_url:
    m["exe"] = {
        "version": version(Path(a.main)),
        "url": a.exe_url,
        "sha256": sha(Path(a.exe), lf=False)
    }
elif "exe" in old:
    m["exe"] = old["exe"]  # tidak rilis exe baru -> pertahankan entri lama

result_json = json.dumps(m, indent=2)
out_path.write_text(result_json, encoding="utf-8")
print(result_json)

