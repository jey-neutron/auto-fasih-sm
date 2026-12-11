"""updater.py -- DIBUNDEL di exe. Cek & pasang update core.py / plugins/*.py / exe dari GitHub.
Hanya pakai library bawaan python (urllib, hashlib, json)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

import pluginloader

MANIFEST_URL = "https://raw.githubusercontent.com/jey-neutron/auto-fasih-sm/masterv3/version.json"   # <-- ganti
_NAME_RE = re.compile(r"^[A-Za-z0-9_]+\.py$")


def vtuple(v):
    """'v2.5.11' -> (2,5,11) supaya 2.5.9 < 2.5.11 (bukan dibanding sebagai string)."""
    return tuple(int(x) for x in re.findall(r"\d+", str(v))) or (0,)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _get(url, timeout=20):
    if not url.startswith("https://"):
        raise ValueError(f"URL harus https: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "AutoFasihSM-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_manifest(url=MANIFEST_URL):
    # ?t= supaya gak kena cache CDN github (raw suka nyimpen ~5 menit)
    return json.loads(_get(f"{url}?t={int(time.time())}").decode("utf-8"))


def check(base_dir, exe_version, url=MANIFEST_URL):
    """Return list item yg perlu diupdate: {'kind','name','local','remote','url','sha256'}."""
    m = fetch_manifest(url)
    items = []

    def add(kind, name, local, info):
        if not all(k in info for k in ("version", "url", "sha256")):
            return
        if vtuple(info["version"]) > vtuple(local or "0"):
            items.append({"kind": kind, "name": name, "local": local or "-", "remote": info["version"],
                            "url": info["url"], "sha256": info["sha256"].lower()})

    if "exe" in m and getattr(sys, "frozen", False):          # exe hanya diupdate kalau memang jalan sbg exe
        add("exe", os.path.basename(sys.executable), exe_version, m["exe"])
    if "core" in m and base_dir:
        add("core", "core.py", pluginloader.read_file_version(_core_local_path(base_dir)), m["core"])
    for name, info in (m.get("plugins") or {}).items():
        if _NAME_RE.match(name) and base_dir:                  # cegah path traversal
            add("plugin", name, pluginloader.read_file_version(os.path.join(base_dir, "plugins", name)), info)
    return items


def _dest(base_dir, it):
    if it["kind"] == "core":
        return _core_local_path(base_dir)
    return os.path.join(base_dir, "plugins", it["name"])

def apply(items, base_dir, log=print):
    """Download SEMUA dulu + verifikasi (sha256 & syntax), baru ditimpa. Gagal satu = batal semua.
    File lama dicadangkan ke backup/. Return (daftar file terupdate, item exe atau None)."""
    staged, exe_item = [], None
    for it in items:
        if it["kind"] == "exe":
            exe_item = it
            continue
        data = _get(it["url"], 60)
        if sha256_bytes(data) != it["sha256"]:
            raise ValueError(f"Hash {it['name']} tidak cocok -> update dibatalkan")
        compile(data, it["name"], "exec")                       # pastikan syntax valid
        staged.append((it, data))
        log(f"Terunduh & valid: {it['name']} {it['remote']}")

    updated = []
    for it, data in staged:
        dest = _dest(base_dir, it)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.exists(dest):
            bak = os.path.join(base_dir, "backup", os.path.relpath(dest, base_dir))
            os.makedirs(os.path.dirname(bak), exist_ok=True)
            shutil.copy2(dest, bak)
        with open(dest + ".new", "wb") as f:
            f.write(data)
        os.replace(dest + ".new", dest)                         # atomic
        updated.append(f"{it['name']} {it['local']} -> {it['remote']}")
    return updated, exe_item


def rollback(base_dir):
    """Balikin file dari backup/ (dipakai kalau core/plugin baru gagal di-load). True kalau ada yg dibalikin."""
    if not base_dir:
        return False
    bdir, restored = os.path.join(base_dir, "backup"), False
    for root, _, files in os.walk(bdir):
        for f in files:
            src = os.path.join(root, f)
            dst = os.path.join(base_dir, os.path.relpath(src, bdir))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            restored = True
    if restored:
        shutil.rmtree(bdir, ignore_errors=True)                 # supaya gak rollback berulang
    return restored


def stage_exe_and_restart(item, base_dir, log=print):
    """Download exe baru, verifikasi, lalu jalankan .bat yg menunggu exe ini tutup -> timpa -> start lagi.
    Setelah return True, main app HARUS langsung menutup diri (root.destroy / sys.exit)."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise RuntimeError("Update exe hanya untuk Windows (versi exe)")
    exe_path = sys.executable
    new_path = exe_path + ".new"
    data = _get(item["url"], 600)
    if sha256_bytes(data) != item["sha256"]:
        raise ValueError("Hash exe tidak cocok -> update dibatalkan")
    with open(new_path, "wb") as f:
        f.write(data)
    bat = os.path.join(base_dir, "_update_exe.bat")
    with open(bat, "w") as f:
        f.write(f'''@echo off
set n=0
:retry
timeout /t 1 /nobreak >nul
move /y "{new_path}" "{exe_path}" >nul 2>&1
if errorlevel 1 (
  set /a n+=1
  if %n% lss 40 goto retry
  exit /b 1
)
start "" "{exe_path}"
(goto) 2>nul & del "%~f0"
''')
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")   # exe baru harus ekstrak sendiri, jangan pakai _MEI lama
    env.pop("_MEIPASS2", None)
    subprocess.Popen(["cmd", "/c", bat], env=env, close_fds=True,
                     creationflags=0x08000000 | 0x00000008)     # NO_WINDOW | DETACHED
    log("Exe baru siap, aplikasi akan restart...")
    return True


def check_async(base_dir, exe_version, on_result, on_error=None, url=MANIFEST_URL):
    """Cek di thread terpisah (UI gak nge-freeze). Callback jalan di thread itu -> di tkinter bungkus root.after(0, ...)."""
    def work():
        try:
            on_result(check(base_dir, exe_version, url))
        except Exception as e:
            if on_error:
                on_error(e)
    threading.Thread(target=work, daemon=True).start()

def _core_local_path(base_dir):
    in_core_dir = os.path.join(base_dir, "core", "core.py")
    if os.path.exists(in_core_dir) or os.path.isdir(os.path.join(base_dir, "core")):
        return in_core_dir
    return os.path.join(base_dir, "core.py")