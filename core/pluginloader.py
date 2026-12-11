"""pluginloader.py -- DIBUNDEL di exe (import statis dari main).
Memuat core.py + plugins/*.py dari folder di samping exe, tiap kali dipanggil (refresh = baca ulang file)."""
import importlib.util
import inspect
import os
import re
import sys
import traceback
import types

sys.dont_write_bytecode = True      # jangan bikin folder __pycache__ di samping exe
ADMIN_MARKER = "tempuserJN.txt"     # kalau ada + file *_dev.py ada -> pakai file dev (sama seperti sebelumnya)
_VER_RE = re.compile(r"^(?:CORE_VERSION|PLUGIN_VERSION)\s*=\s*['\"]([^'\"]+)['\"]", re.M)


class LoadResult:
    def __init__(self):
        self.funcs = {}        # nama -> fungsi (core + semua plugin)
        self.errors = []       # plugin yg gagal / bentrok nama
        self.dev_files = []    # file *_dev.py yg dipakai (mode admin)
        self.base_dir = None


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    here = os.path.dirname(os.path.abspath(__file__))
    # Jika file ini berada di dalam folder 'core', naik 1 tingkat ke root proyek
    if os.path.basename(here).lower() == "core":
        return os.path.dirname(here)
    return here


def find_base_dir():
    """Folder root proyek yg punya core/core.py (atau di sampingnya / subfolder dist/)."""
    candidates = [
        app_dir(),
        os.path.dirname(app_dir()),
        os.path.join(app_dir(), "dist"),
    ]
    for d in candidates:
        if not d:
            continue
        if (
            os.path.exists(os.path.join(d, "core", "core.py"))
            or os.path.exists(os.path.join(d, "core", "core_dev.py"))
            or os.path.exists(os.path.join(d, "core.py"))
            or os.path.exists(os.path.join(d, "core_dev.py"))
        ):
            return d
    return app_dir()


def _core_file_path(base, admin, res):
    """Cari core_dev.py (jika mode admin) atau core.py di folder core/ lalu fallback ke base."""
    for folder in (os.path.join(base, "core"), base):
        dev = os.path.join(folder, "core_dev.py")
        plain = os.path.join(folder, "core.py")
        if admin and os.path.exists(dev):
            res.dev_files.append(os.path.relpath(dev, base))
            return dev
        if os.path.exists(plain):
            return plain
    raise FileNotFoundError(f"core.py tidak ditemukan di {os.path.join(base, 'core')} maupun {base}")


def read_file_version(path):
    """Baca CORE_VERSION / PLUGIN_VERSION dari teks file TANPA menjalankannya. None kalau gak ada."""
    try:
        with open(path, encoding="utf-8") as f:
            m = _VER_RE.search(f.read())
        return m.group(1) if m else None
    except OSError:
        return None


def _load_file(modname, path):
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(modname, None)
        raise
    return mod


def _own_funcs(mod):
    """Hanya fungsi yg DIDEFINISIKAN di modul itu (bukan hasil import)."""
    return {n: o for n, o in vars(mod).items()
            if inspect.isfunction(o) and o.__module__ == mod.__name__}


def _pick(folder, stem, admin, res):
    dev = os.path.join(folder, stem + "_dev.py")
    if admin and os.path.exists(dev):
        res.dev_files.append(os.path.relpath(dev, res.base_dir))
        return dev
    return os.path.join(folder, stem + ".py")


def _err_text(fname, e):
    line = getattr(e, "lineno", None)
    if line is None:
        tb = traceback.extract_tb(e.__traceback__)
        line = tb[-1].lineno if tb else "?"
    return f"{fname}: {type(e).__name__}: {e} (baris {line})"


def load_all(reload_core=True):
    """Load core + plugins. Raise kalau core gagal; plugin yg gagal cuma dicatat di .errors."""
    import importlib
    importlib.invalidate_caches()
    res = LoadResult()
    res.base_dir = base = find_base_dir()
    if base is None:
        raise FileNotFoundError("core.py tidak ditemukan di folder exe maupun folder dist/")
    admin = os.path.exists(os.path.join(base, ADMIN_MARKER)) or os.path.exists(ADMIN_MARKER)

    # 1. core (jangan di-reload kalau ada proses jalan -> state lock/counter tetap)
    if reload_core or "core" not in sys.modules:
        sys.modules.pop("core", None)
        core = _load_file("core", _core_file_path(base, admin, res))
    else:
        core = sys.modules["core"]
    res.funcs.update(_own_funcs(core))
    core_names = set(res.funcs)

    # 2. plugins: bikin package 'plugins' virtual, supaya antar-plugin bisa `from plugins import addon`
    for k in [k for k in sys.modules if k == "plugins" or k.startswith("plugins.")]:
        del sys.modules[k]
    pdir = os.path.join(base, "plugins")
    pkg = types.ModuleType("plugins")
    pkg.__path__ = [pdir]
    sys.modules["plugins"] = pkg

    info, stems = {}, set()
    if os.path.isdir(pdir):
        for f in os.listdir(pdir):
            if not f.endswith(".py") or f.startswith("_"):
                continue
            stem = f[:-3]
            if stem.endswith("_dev"):
                if not admin:
                    continue
                stem = stem[:-4]
            stems.add(stem)

    owner = {}
    for stem in sorted(stems):
        fname = stem + ".py"
        try:
            mod = _load_file(f"plugins.{stem}", _pick(pdir, stem, admin, res))
        except Exception as e:
            res.errors.append(_err_text(fname, e))
            continue
        setattr(pkg, stem, mod)
        funcs = _own_funcs(mod)
        for n, o in funcs.items():
            if n in core_names:
                res.errors.append(f"{fname}: fungsi '{n}' bentrok dgn core.py, diabaikan")
            else:
                if n in owner:
                    res.errors.append(f"{fname}: fungsi '{n}' menimpa milik {owner[n]}")
                owner[n] = fname
                res.funcs[n] = o
        info[fname] = {"version": getattr(mod, "PLUGIN_VERSION", "-"),
                        "funcs": {n: (o.__doc__ or "") for n, o in funcs.items()}}

    core.PLUGINS = info
    core.LOAD_ERRORS = list(res.errors)
    return res
