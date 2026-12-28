r"""build.py -- pengganti perintah pyinstaller manual. 
Jalankan dari root: .\.venv\Scripts\python.exe core\build.py
Atau dari folder core: ..\.venv\Scripts\python.exe build.py"""
import ast
import importlib.util
import subprocess
import sys
from pathlib import Path
import os

# Otomatis deteksi ROOT baik skrip dijalankan dari dalam core/ maupun dari root
HERE = Path(__file__).resolve().parent
ROOT_DIR = HERE.parent if HERE.name.lower() == "core" else HERE

# MAIN_SCRIPT = HERE / "Auto_Fasih_SM_dev.py"
MAIN_SCRIPT = ROOT_DIR / "Auto_Fasih_SM_dev.py"
CORE_SCRIPT = HERE / "core.py"
PLUGINS_DIR = ROOT_DIR / "plugins"
ASSETS_DIR = ROOT_DIR / "assets"
ICON_PATH = ASSETS_DIR / "ikonku.ico"

BUNDLED_LOCAL = {"pluginloader", "updater"}
EXTERNAL_LOCAL = {"core", "plugins"}
ALL_LOCAL = BUNDLED_LOCAL | EXTERNAL_LOCAL

def modules_in(path: Path) -> set[str]:
    found = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            found.update(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            found.add(n.module)
            for a in n.names:
                try:
                    if importlib.util.find_spec(f"{n.module}.{a.name}"):
                        found.add(f"{n.module}.{a.name}")
                except Exception:
                    pass
    return {m for m in found if m.split(".")[0] not in ALL_LOCAL}

files_to_scan = [CORE_SCRIPT]
if PLUGINS_DIR.exists():
    for p in sorted(PLUGINS_DIR.glob("*.py")):
        if p.is_file() and not p.name.startswith("_") and not p.name.endswith("_dev.py"):
            files_to_scan.append(p)

hidden = set()
for p in files_to_scan:
    hidden |= modules_in(p)

cmd = [
    sys.executable, "-m", "PyInstaller", "--onefile", "--noconsole",
    "--paths", str(HERE),
    "--add-data", f"{ASSETS_DIR}{os.pathsep}assets",
    f"--icon={ICON_PATH}",
    "--name", "Auto_Fasih_SM",
]

# Modul lokal yang tetap di luar .exe (jangan ikut di-bundle)
for mod in sorted(EXTERNAL_LOCAL):
    cmd += ["--exclude-module", mod]

# Modul lokal yang WAJIB ikut di-bundle ke dalam .exe
for mod in sorted(BUNDLED_LOCAL):
    cmd += ["--hidden-import", mod]

for h in sorted(hidden):
    cmd += ["--hidden-import", h]
    
cmd.append(str(MAIN_SCRIPT))

print("Hidden imports:", ", ".join(sorted(hidden)))
# Output folder dist/ dan build/ akan diletakkan di ROOT_DIR
sys.exit(subprocess.call(cmd, cwd=ROOT_DIR))
