import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

REPO_RAW_BASE = "https://raw.githubusercontent.com/jey-neutron/auto-fasih-sm/masterv3"
RELEASE_URL_FMT = "https://github.com/jey-neutron/auto-fasih-sm/releases/download/{tag}/{exe_name}"
EXE_NAME = "Auto_Fasih_SM.exe"

VER_RE = re.compile(r"^(?:CORE_VERSION|PLUGIN_VERSION|EXE_VERSION)\s*=\s*['\"]([^'\"]+)['\"]", re.M)


def read_ver(path):
    with open(path, encoding="utf-8") as f:
        m = VER_RE.search(f.read())
    if not m:
        raise RuntimeError(f"Versi tidak ditemukan di {path}")
    return m.group(1)


def sha256_file(path, lf=True):
    data = open(path, "rb").read()
    if lf:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def build_manifest(root, exe_ver=None, exe_url=None):
    out_path = os.path.join(root, "version.json")
    old = json.load(open(out_path, encoding="utf-8")) if os.path.exists(out_path) else {}

    core_path = os.path.join(root, "core", "core.py")
    manifest = {
        "core": {
            "version": read_ver(core_path),
            "url": f"{REPO_RAW_BASE}/core/core.py",
            "sha256": sha256_file(core_path, lf=True),
        },
        "plugins": {},
    }

    plugins_dir = os.path.join(root, "plugins")
    if os.path.isdir(plugins_dir):
        for fname in sorted(os.listdir(plugins_dir)):
            if fname.endswith(".py") and not fname.startswith("_") and not fname.endswith("_dev.py"):
                fpath = os.path.join(plugins_dir, fname)
                manifest["plugins"][fname] = {
                    "version": read_ver(fpath),
                    "url": f"{REPO_RAW_BASE}/plugins/{fname}",
                    "sha256": sha256_file(fpath, lf=True),
                }

    if exe_ver and exe_url:
        built_exe = os.path.join(root, "dist", EXE_NAME)
        manifest["exe"] = {
            "version": exe_ver,
            "url": exe_url,
            "sha256": sha256_file(built_exe, lf=False),
        }
    elif "exe" in old:
        manifest["exe"] = old["exe"]

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"[OK] {out_path} diperbarui.")


def main():
    parser = argparse.ArgumentParser(description="Rilis update file atau file + compile exe")
    parser.add_argument("--exe", metavar="TAG", help="Jika diisi (misal v1.0.1), ikut compile exe & set manifest exe")
    args = parser.parse_args()

    admin_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(admin_dir)

    if args.exe:
        # main_py = os.path.join(root, "core", "Auto_Fasih_SM_dev.py")
        main_py = os.path.join(root, "Auto_Fasih_SM_dev.py")
        exe_ver = read_ver(main_py)
        if exe_ver != args.exe:
            print(f"[PERINGATAN] EXE_VERSION di main ({exe_ver}) != argumen --exe ({args.exe})")

        build_py = os.path.join(root, "core", "build.py")
        rc = subprocess.call([sys.executable, build_py], cwd=root)
        if rc != 0:
            sys.exit(rc)

        src_exe = os.path.join(root, "dist", EXE_NAME)
        dst_exe = os.path.join(root, EXE_NAME)
        shutil.copy2(src_exe, dst_exe)
        print(f"[OK] {EXE_NAME} disalin ke {dst_exe}")

        exe_url = RELEASE_URL_FMT.format(tag=args.exe, exe_name=EXE_NAME)
        build_manifest(root, exe_ver=exe_ver, exe_url=exe_url)

        print("\n=== LANGKAH SELANJUTNYA ===")
        print(f"1. Upload file '{dst_exe}' ke GitHub Releases dengan tag '{args.exe}'.")
        print("2. Push perubahan kode + version.json ke GitHub:")
        print("   git add .")
        print(f'   git commit -m "Release {args.exe}"')
        print("   git push")
    else:
        build_manifest(root)
        print("\n=== LANGKAH SELANJUTNYA ===")
        print("Push file yang diupdate (core.py / plugins/*.py) + version.json ke GitHub:")
        print("   git add core/ plugins/ version.json")
        print('   git commit -m "Update core/plugins"')
        print("   git push")


if __name__ == "__main__":
    main()
