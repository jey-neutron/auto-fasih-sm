# =====================================================================
# core.py  -- INTI Auto-Fasih-SM (browser, login SSO, request API, worker, dll)
# File ini di-load dari LUAR exe oleh pluginloader.py, jadi bisa di-patch tanpa compile ulang.
# Plugin (plugins/*.py) mengambil fungsi inti dari sini: `from core import __check_stop, ...`
# =====================================================================
import os
import threading

# =====================================================================
# KONFIGURASI USER (Silakan ubah jika lokasi Chrome berbeda)
# =====================================================================
USER_BROWSER_PATH = r"C:\chrome-win\chrome.exe"

# =====================================================================
# KONFIGURASI SISTEM
# =====================================================================
CORE_VERSION = "v3.2.1"
APP_VERSION = CORE_VERSION  # alias, dipakai ver() & judul window

# --- Request & worker ---
TIMEOUT_REQUEST = 60000  # ms
ROW_REQUEST = 100  # jml row per request getlistdata
MAX_WORKERS = 3  # jml tab/worker
MAX_RETRY = 30  # jml refresh/error berturut sebelum worker stop
SERVER_ROW_CAP = 1000  # batas server: 1 query max 1000 baris
MAX_REGION_LEVEL = 4  # 1 prov, 2 kab, 3 kec, 4 desa

# --- Jeda getlistdata (detik; tuple = (min, max) acak) ---
PAGE_BATCH_SIZE = 5  # tiap N halaman -> jeda panjang
PAGE_DELAY = (3.0, 8.0)  # jeda antar halaman
BATCH_PAUSE = (20.0, 30.0)  # jeda panjang tiap PAGE_BATCH_SIZE halaman
REGION_PAUSE = (10.0, 15.0)  # jeda saat pindah wilayah (kec/desa)
REGION_PAUSE_PER_PAGE = 1.0  # tambahan jeda per halaman yg baru diambil
REGION_PAUSE_EXTRA_MAX = 15.0  # batas atas tambahan jeda di atas
REGION_LIST_PAUSE = (1.0, 2.5)  # jeda sebelum GET daftar wilayah
DIAG_PAUSE = (1.0, 2.0)  # jeda antar probe diagnosa

# --- Jeda approve / get data per row (detik) ---
ROW_DELAY = (1.0, 3.0)  # jeda setelah 1 row selesai
STEP_DELAY = (1.0, 2.0)  # jeda antar langkah approve/reject
WORKER_STAGGER = (0.0, 4.0)  # jeda awal acak, sekali per worker thread
REFRESH_PAUSE = (3.0, 8.0)  # jeda acak sebelum refresh page utama
HIT_PAUSE_EVERY = 10 * MAX_WORKERS  # tiap N hit API -> semua worker rehat
HIT_PAUSE = (20.0, 40.0)
BIG_PAUSE_EVERY = 100  # tiap N hit API -> rehat panjang
BIG_PAUSE = (45.0, 75.0)

# --- Retry & rate-limit ---
SUCCESS_FALSE_RETRIES = 3  # retry bila success=false; habis -> raise ValueError
SUCCESS_FALSE_BASE_SEC = 8  # backoff dasar (dobel tiap percobaan)
REQUEST_RETRIES = 4  # retry error jaringan/transient (429/5xx/timeout)
REQUEST_RETRY_BASE_SEC = 5
RETRY_MAX_BACKOFF = 60
CONSECUTIVE_429_LIMIT = 5  # 429 beruntun segini -> stop (kemungkinan WAF block)
COOLDOWN_BUFFER = 10  # tambahan detik di atas cooldown global 429
MAX_REAUTH = 3  # maks re-auth per run sebelum berhenti (progress tersimpan)
REAUTH_PAUSE = (20.0, 40.0)  # jeda setelah re-auth sukses

# --- Deteksi error (cocokkan teks respons/exception, huruf kecil) ---
BOT_MARKERS = (
    "bot detected",
    "bot_detected",
    "f5_cspm",
    "challenges.f5.com",
    "f5challenge",
)
BOT_RETRIES = 3
TRANSIENT_MARKERS = (
    "429",
    "502",
    "503",
    "504",
    "408",
    "timeout",
    "timed out",
    "http/2 stream",
    "unexpected eof",
    "connection",
)
REAUTH_MARKERS = ("401", "403", "405")

# --- State runtime (bukan konstanta, jangan diubah manual) ---
_RL = {"cooldown_until": 0.0, "consec_429": 0}  # state rate-limit global
_tl = threading.local()  # penanda stagger per worker thread

# --- Browser ---
CHROME_PORT = "http://localhost:9222"
BROWSER_TYPE = "chromium"


def __cari_browser_path(custom_path):
    # 1. Cek inputan user terlebih dahulu (jika diisi dan filenya ada)
    if custom_path and os.path.exists(custom_path):
        return custom_path

    # 2. Fallback: Cek lokasi instalasi default Chrome & Edge di Windows
    default_paths = [
        os.path.expandvars(
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"
        ),  # Chrome 64-bit
        os.path.expandvars(
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
        ),  # Chrome 32-bit
        os.path.expandvars(
            r"%LocalAppData%\Google\Chrome\Application\chrome.exe"
        ),  # Chrome User-level
        os.path.expandvars(
            r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
        ),  # Edge 64-bit
        os.path.expandvars(
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
        ),  # Edge Alternatif
    ]

    for path in default_paths:
        if os.path.exists(path):
            return path

    # 3. Jika tetap tidak ketemu, kembalikan inputan awal agar error-nya jelas
    return custom_path


BROWSER_PATH = __cari_browser_path(USER_BROWSER_PATH)

# diisi otomatis oleh pluginloader.load_all() -> dipakai help() & ver()
PLUGINS = {}  # {'mitra.py': {'version': ..., 'funcs': {nama: docstring}}}
LOAD_ERRORS = []  # plugin yg gagal di-load

# konfig
import csv
import copy
import inspect
import json
import random
import sys
import time
import uuid
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from urllib.parse import unquote, urlparse, parse_qs, urlencode
from datetime import datetime
from pathlib import Path

# =====================================================================
# FUNC INTRODUCTION
# =====================================================================


def help(instance, var=""):
    """Get list of functions, jalankan dengan pilihan 'NonApprov'"""
    # nama2 ini disembunyikan dari dropdown (dipakai main app lewat return value)
    exclude_fun_list = [
        "datetime",
        "sync_playwright",
        "expect",
        "unquote",
        "PlaywrightTimeoutError",
        "LZString",
        "ThreadPoolExecutor",
        "wait",
        "isdone",
        "configvar", 'getrandomcat','render'
    ]
    try:
        if var != "":
            instance.isdone = 0
            instance.log_message("List of available functions:")

            def tulis(judul, daftar):
                instance.log_area.insert("end", f"\n== {judul} ==\n", "red_tag")
                for nama, doc in daftar.items():
                    instance.log_area.insert("end", "[-]")
                    instance.log_area.insert("end", f" {nama}", "red_tag")
                    instance.log_area.insert(
                        "end", f" ({(doc or '').strip().lower()})\n"
                    )
                instance.log_area.see("end")

            # fungsi milik core.py sendiri (bukan hasil import)
            core_funcs = {
                n: o.__doc__
                for n, o in globals().items()
                if inspect.isfunction(o)
                and o.__module__ == __name__
                and not n.startswith("_")
                and n not in exclude_fun_list
            }
            tulis(f"core.py {CORE_VERSION}", core_funcs)

            # fungsi dari tiap plugin
            for fname, info in PLUGINS.items():
                daftar = {
                    n: d
                    for n, d in info.get("funcs", {}).items()
                    if not n.startswith("_")
                }
                tulis(f"plugins/{fname} {info.get('version', '')}", daftar)
            for err in LOAD_ERRORS:
                instance.log_area.insert("end", f"[!] gagal load: {err}\n", "red_tag")

            instance.log_area.insert("end", "\n[-] NOTE Tambahan:")
            instance.log_area.insert(
                "end", "\n[-] Get List Data khusus buat fasih-sm aja"
            )
            instance.log_area.insert(
                "end",
                "\n[-] Kosongin 'Fungsi Tambahan'/Pilih 'opsional' jika misal mau approval aja tanpa get data fasih-sm",
            )
            instance.log_area.insert(
                "end",
                "\n[-] Anda bisa mengganti isian default username sso dengan mengisi file 'tempuser.txt' ",
            )

            instance.log_area.insert(
                "end", "\n\n[-] Format variable extra di Get List Data:"
            )

            format_extra = [
                ("''", " → perilaku lama."),
                ("'getall'", " → ikut filter UI."),
                (
                    "'getall:51,5103'",
                    " → wilayah ditentukan lewat kode. Bisa sampai level region 4",
                ),
                (
                    "'getall@<groupId>'",
                    " → groupId diisi langsung. Deteksi dan listener dilewati, jadi kamu tidak perlu klik level wilayah dulu.",
                ),
                ("'getall@<groupId>:51,5103'", " → kombinasi keduanya."),
            ]
            for kode, ket in format_extra:
                instance.log_area.insert("end", "\n    ")
                instance.log_area.insert("end", kode, "red_tag")
                instance.log_area.insert("end", ket)

            instance.log_area.insert("end", "\n")
            instance.log_area.see("end")
            instance.isdone = 1
        return exclude_fun_list
    except Exception as e:
        instance.log_message(f"Error: {e}", "red_tag")


def getrandomcat(instance, var=1):
    """Who knows"""
    listres = [
        "      /\\___/\\\n     ( - . - )  Zzz\n    /  \\___/  \\\n   (___________)",
        '     /\\_/\\\n   =( -.- )=  Zzz\n    (  "  )__',
        "   /\\/\\  \n  ( u.u) Zzz\n  (_)(_)__",
        '   /\\_/\\\n  (=-.-=)  zzZ\n  (")(")__',
        "  |\\_/,|   \n  | u.u|  zzZ\n  (  w  )  ",
        "    /\\_/\\\n  =( u.u )=  Zzz\n  __(__)",
        "   /\\___/\\\n  ( - . - ) zZz\n  [=======]",
    ]
    if var != 1:
        try:
            var = int(var)
            if var >= len(listres):
                instance.log_message(f"Melebihi max list ({len(listres)})", "red_tag")
                var = random.randint(0, len(listres) - 1)
        except Exception as e:
            instance.log_message(f"Err: {e}", "red_tag")
            var = random.randint(0, len(listres) - 1)
        instance.log_message(f"Selected: {var}")
        res = listres[var]
    else:
        res = random.choice(listres)
    instance.log_area.insert("end", f"\n{res}\n")
    instance.log_area.see("end")
    __check_stop(instance)


_UI_SRV = {"url": None}


def __ui_url(instance):
    """URL index.html langsung via file:// (tanpa HTTP server lokal)."""
    if _UI_SRV.get("url"):
        return _UI_SRV["url"]

    os_path = instance.getassets("index.html", ospath=True)
    if os_path:
        folder = os.path.dirname(os_path)
        #instance.log_message(f"Folder index.html: {folder}")
        if os.path.exists(os_path):
            file_url = Path(os_path).resolve().as_uri()
            _UI_SRV["url"] = file_url
            return file_url

    fileurl = instance.getassets("index.html")
    if fileurl:
        _UI_SRV["url"] = fileurl
    return fileurl


def __open_ui_tab(instance, ctx, status="running", front=True, back_to=None):
    """Buka/pakai tab UI (index.html) TANPA menyentuh tab kerja.
    Menggunakan satu jalur Playwright (ctx.new_page) agar objek Page selalu
    terdaftar di context dan bisa di-evaluate/bring_to_front."""
    url = __ui_url(instance)
    if not url:
        raise ValueError("getassets() gagal: folder assets/index.html tidak ketemu")

    def _all_pages():
        pages = list(ctx.pages)
        try:
            browser = getattr(ctx, "browser", None)
            if browser:
                for bctx in browser.contexts:
                    for pg in bctx.pages:
                        if pg not in pages:
                            pages.append(pg)
        except Exception:
            pass
        return pages

    def _is_ui_page(pg):
        try:
            u = pg.url or ""
            if u.startswith(url):
                return True
            pu, pr = urlparse(url), urlparse(u)
            path_norm = (pr.path or "").replace("\\", "/").lower()
            if path_norm.endswith("/index.html") and pr.scheme in ("http", "file"):
                if pu.scheme == "http" and pr.hostname in ("127.0.0.1", "localhost"):
                    return True
                if pu.scheme == "file" and pr.scheme == "file":
                    return True
        except Exception:
            pass
        return False

    def _find():
        for pg in _all_pages():
            if _is_ui_page(pg):
                return pg
        return None

    ui = _find()
    if ui is None:
        ui = ctx.new_page()
        ui.goto(url, wait_until="domcontentloaded", timeout=10000)

    try:
        if (ui.url or "") in ("", "about:blank"):
            ui.goto(url, wait_until="domcontentloaded", timeout=10000)
        ui.wait_for_selector("body", state="attached", timeout=8000)
        if status != 1:
            ui.evaluate(
                "s => { if (document.body) document.body.setAttribute('data-status', s); }",
                str(status),
            )
    except Exception as e:
        instance.log_message(
            f"# Tab UI terbuka tapi status belum diset ({str(e)[:80]})", "red_tag"
        )

    if front:
        try:
            ui.bring_to_front()
        except Exception:
            pass
    elif back_to is not None:
        try:
            back_to.bring_to_front()
        except Exception:
            pass
    return ui



def render(instance, var):
    """Memanggil index.html dengan pilihan variable terlampir, var='done', 'running', 'ready'.
    Dibuka di tab UI sendiri (tab Fasih tidak disentuh). Butuh __open_ui_tab dari get_list_data_v2.py.
    """
    p_instance, ctx, page = __get_playwright_page()  # konek ke playwr
    instance.log_message(
        f'Rendering HTML. Var="done", "running", "ready". Chosen: {var} '
    )
    try:
        __open_ui_tab(instance, ctx, var, front=True)
        instance.log_message("Selesai")
    except Exception as e:
        instance.log_message(f"Gagal render: {str(e)[:150]}", "red_tag")
    finally:
        p_instance.stop()
        instance.isdone = 1


# =====================================================================
# FUNC GET LIST DATA  (v2: checkpoint/resume, re-auth, fetch via tab browser)
# =====================================================================


class BotDetected(Exception):
    """Session ditolak (F5 bot challenge / 401 / 403 / 405). Perlu login ulang."""


class ServerUnhealthy(Exception):
    """429 beruntun berkali-kali: kemungkinan WAF block / maintenance."""


_EXTRA_TRANSIENT = ("timeout", "http 429", "http 5", "http 0", "fetch error")
_FETCH_DROP_PREFIX = (
    "sec-",
    "user-agent",
    "referer",
    "origin",
    "accept-encoding",
    "connection",
    "cookie",
    "content-length",
    "host",
)


def __sleep(instance, seconds):
    """Sleep per 1 detik supaya tombol stop tetap responsif."""
    end = time.monotonic() + seconds
    while True:
        __check_stop(instance)
        left = end - time.monotonic()
        if left <= 0:
            return
        time.sleep(min(1.0, left))


def __sleep_jitter(instance, rng, reason="", extra=0.0, log=True):
    """Tidur acak dalam rentang rng (+ extra). log=False untuk jeda pendek."""
    t = random.uniform(*rng) + extra
    if log:
        instance.log_message(f"  ~ jeda {t:.1f}s ({reason})")
    __sleep(instance, t)


def __wait_global_cooldown(instance):
    left = _RL["cooldown_until"] - time.monotonic()
    if left > 0:
        instance.log_message(f"  ~ cooldown 429 aktif, tunggu {left:.0f}s")
        __sleep(instance, left)


def __is_bot_text(x):
    if not isinstance(x, str):
        return False
    low = x.lstrip()[:1]
    if low in ("{", "["):
        return False
    t = x.lower()
    return any(m in t for m in BOT_MARKERS)


# ============================================================================
# REQUEST VIA TAB BROWSER (JS F5 ikut jalan, cookie tetap segar)
# ============================================================================


def __browser_request(
    instance, fpage, method, url, headers, payload=None, prefix_log=""
):
    """fetch() dari dalam tab Fasih. Return JSON (dict/list).
    Raise BotDetected (401/403/405/halaman challenge), RuntimeError('HTTP ...') utk transient, ValueError utk lainnya.
    """
    method = method.upper()
    hdr = {
        k: v
        for k, v in (headers or {}).items()
        if not k.lower().startswith(_FETCH_DROP_PREFIX)
    }

    # csrf paling baru dari cookie
    for c in fpage.context.cookies():
        if c["name"] == "XSRF-TOKEN":
            for k in [k for k in hdr if k.lower() == "x-xsrf-token"]:
                hdr.pop(k)
            hdr["x-xsrf-token"] = unquote(c["value"])
            break

    hdr.setdefault("accept", "application/json")
    hdr.setdefault("x-requested-with", "XMLHttpRequest")
    body = None
    if method in (
        "GET",
        "PUT",
    ):  # PUT: data lewat query string (sama seperti __run_api_request)
        if payload:
            url = f"{url}?{urlencode(payload)}"
    else:
        body = json.dumps(payload, default=str)
        if not any(k.lower() == "content-type" for k in hdr):
            hdr["content-type"] = "application/json"

    # tab harus ada di origin yang sama dgn API
    try:
        if urlparse(fpage.url).netloc != urlparse(url).netloc and _RL.get("fasih_url"):
            fpage.goto(_RL["fasih_url"], wait_until="load")
    except Exception:
        pass

    t0 = time.monotonic()
    start_js = """({method, url, headers, body, timeout, key}) => {
        const ac = new AbortController();
        const st = {done: false, res: null, ac};
        (window.__req ||= {})[key] = st;
        const t = setTimeout(() => ac.abort(), timeout);
        fetch(url, {method, headers, body, credentials: 'include', signal: ac.signal})
            .then(async r => { st.res = {status: r.status, text: await r.text()}; })
            .catch(e => { st.res = {status: 0, text: 'fetch error: ' + String(e)}; })
            .finally(() => { clearTimeout(t); st.done = true; });
    }"""
    poll_js = """key => {
        const s = window.__req && window.__req[key];
        if (!s) return {status: 0, text: 'fetch hilang (tab reload)'};
        if (!s.done) return null;
        delete window.__req[key];
        return s.res;
    }"""
    abort_js = "key => { window.__req?.[key]?.ac.abort(); }"

    key = uuid.uuid4().hex
    try:
        __check_stop(instance)
        instance.log_message(f"{prefix_log}- kirim {method}...")
        fpage.evaluate(start_js, {"method": method, "url": url, "headers": hdr,
                                  "body": body, "timeout": int(TIMEOUT_REQUEST), "key": key})
        deadline = time.monotonic() + TIMEOUT_REQUEST / 1000 + 5
        while True:
            __check_stop(instance)
            res = fpage.evaluate(poll_js, key)
            if res is not None:
                break
            if time.monotonic() > deadline:
                fpage.evaluate(abort_js, key)
                raise TimeoutError("timeout: deadline Python")
            fpage.wait_for_timeout(300)
    except InterruptedError:
        try:
            fpage.evaluate(abort_js, key)
        except Exception:
            pass
        raise
    except Exception as e:  # mis. halaman reload oleh F5 saat evaluate
        try:
            fpage.wait_for_load_state("load", timeout=15000)
        except Exception:
            pass
        instance.log_message(
            f"{prefix_log}- evaluate gagal setelah {time.monotonic() - t0:.1f}s: {str(e)[:80]}",
            "red_tag",
        )
        raise RuntimeError(
            f"timeout/navigasi tab: {str(e).split('Call log:')[0][:100]}"
        )

    status, text = res.get("status", 0), res.get("text", "")
    instance.log_message(
        f"{prefix_log}- {method} {status} {time.monotonic() - t0:.1f}s"
        + ("" if 200 <= status < 300 else f" | {text[:80]!r}")
    )
    if status in (401, 403, 405) or __is_bot_text(text):
        raise BotDetected(f"HTTP {status}: {text[:100]!r}")
    if status == 429:
        raise RuntimeError("HTTP 429")
    if status == 0 or status >= 500:
        raise RuntimeError(f"HTTP {status} {text[:80]}")
    if not (200 <= status < 300):
        raise ValueError(f"HTTP {status}: {text[:150]}")
    if not text.strip():
        raise RuntimeError("HTTP 0 body kosong")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 200 tapi bukan JSON = halaman challenge F5 / login (sama seperti rlak.py: ReauthRequired)
        raise BotDetected(f"HTTP {status} non-JSON: {text[:100]!r}")


def __reauth(instance, fpage, reason, prefix_log=""):
    """Pause, minta user refresh table di tab Fasih, ambil header baru, update semua dict header in-place."""
    _RL["reauth"] = _RL.get("reauth", 0) + 1
    n = _RL["reauth"]
    if n > MAX_REAUTH:
        raise BotDetected(f"Re-auth melebihi {MAX_REAUTH}x: {reason[:100]}")
    instance.log_message(
        f"{prefix_log}! Bot terdeteksi ({reason[:80]}). Re-auth {n}/{MAX_REAUTH}: "
        f"buka TAB FASIH (tab baru), selesaikan challenge bila ada, lalu klik refresh table.",
        "red_tag",
    )
    try:
        fpage.bring_to_front()
    except Exception:
        pass
    try:
        _, _, _, new_h = __get_headers(
            fpage, target_url=_RL["target_url"], reload=False
        )
    except Exception as e:
        raise BotDetected(
            f"Re-auth gagal/timeout: {str(e).split('Call log:')[0][:100]}"
        ) from e
    for d, fn in _RL.get("hdr_targets", []):
        d.clear()
        d.update(fn(new_h))
    _RL["consec_429"] = 0
    _RL["cooldown_until"] = 0.0
    instance.log_message(f"{prefix_log}- Re-auth OK, header diperbarui.", "green_tag")
    __sleep_jitter(instance, REAUTH_PAUSE, "setelah re-auth")


# ============================================================================
# CHECKPOINT
# ============================================================================


def __ckpt_paths(namadf):
    return namadf + ".part.jsonl", namadf + ".done.json"


def __ckpt_clear(namadf):
    for p in __ckpt_paths(namadf):
        try:
            os.remove(p)
        except OSError:
            pass


def __ckpt_load(instance, namadf, sig):
    """Return (rows, done_set). Checkpoint dipakai hanya bila signature (var+filter) sama."""
    part, done = __ckpt_paths(namadf)
    if os.path.exists(part) and os.path.exists(done):
        try:
            with open(done, encoding="utf-8") as f:
                meta = json.load(f)
            if meta.get("sig") == sig:
                rows = []
                with open(part, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            try:
                                rows.append(json.loads(line))
                            except json.JSONDecodeError:
                                pass  # baris terakhir bisa terpotong
                instance.log_message(
                    f"# RESUME: {len(meta.get('done', []))} wilayah selesai, "
                    f"{len(rows)} baris dimuat dari checkpoint",
                    "green_tag",
                )
                return rows, set(meta.get("done", []))
        except Exception:
            pass
    __ckpt_clear(namadf)
    return [], set()


def __ckpt_flush(ck):
    part, done = __ckpt_paths(ck["namadf"])
    tmp = done + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"sig": ck["sig"], "done": sorted(ck["done"])}, f, ensure_ascii=False)
    os.replace(tmp, done)


def __ckpt_leaf(ck, rows, key):
    """Simpan baris wilayah selesai dulu, baru tandai selesai."""
    if not ck:
        return
    part, _ = __ckpt_paths(ck["namadf"])
    if rows:
        with open(part, "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    ck["done"].add(key)
    __ckpt_flush(ck)


def __ckpt_mark(ck, key):
    if ck:
        ck["done"].add(key)
        __ckpt_flush(ck)


# ============================================================================
# HELPER
# ============================================================================


def __parse_var(var):
    """Format: 'getall' | 'getall:51,5103' | 'getall@<groupId>' | 'getall@<groupId>:51,5103'
    Return (getall, group_id, codes)."""
    v = (var or "").strip()
    if not v.lower().startswith("getall"):
        return False, "", []
    rest, codes_part = v[6:], ""
    if ":" in rest:
        rest, codes_part = rest.split(":", 1)
    group_id = rest[1:].strip() if rest.startswith("@") else ""
    codes = [c.strip() for c in codes_part.split(",") if c.strip()]
    return True, group_id, codes


def __find_group_id(obj):
    """Cari key 'groupId' (rekursif) di payload hasil capture."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in ("groupid", "regiongroupid") and v:
                return str(v)
        for v in obj.values():
            r = __find_group_id(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = __find_group_id(v)
            if r:
                return r
    return ""


def __watch_group_id(page):
    """Pasang listener: tangkap groupId dari request region/levelN yang dipicu user di UI."""
    box = {"id": ""}

    def _on_request(req):
        try:
            if "/region/level" in req.url:
                q = parse_qs(urlparse(req.url).query)
                if q.get("groupId"):
                    box["id"] = q["groupId"][0]
        except Exception:
            pass

    page.on("request", _on_request)
    return box, _on_request


def __region_headers(api_headers):
    """Header capture dipakai ulang untuk GET region, tapi buang header khusus body POST."""
    if not isinstance(api_headers, dict) or not api_headers:
        return {}
    skip = {"content-length", "content-type", "host"}
    return {k: v for k, v in api_headers.items() if k.lower() not in skip}


def __pick_region(regions, code):
    """Pilih wilayah dari list berdasarkan fullCode, code, atau potongan nama."""
    kode = (code or "").strip()
    if not regions or not kode:
        return None
    for r in regions:
        if (r.get("fullCode") or "") == kode:
            return r
    for r in regions:
        if (r.get("code") or "") == kode:
            return r
    for r in regions:
        if kode.lower() in (r.get("name") or "").lower():
            return r
    return None


def __dedup_rows(rows):
    """Buang duplikat berdasarkan 'id'. Return (rows_unik, jumlah_duplikat)."""
    seen, out = set(), []
    for r in rows:
        rid = r.get("id")
        if rid is not None:
            if rid in seen:
                continue
            seen.add(rid)
        out.append(r)
    return out, len(rows) - len(out)


def __list_region_children(
    instance, fpage, api_url, group_id, level, parent_fullcode, headers, prefix_log=""
):
    """GET daftar wilayah pada `level` (lewat tab Fasih).
    level1: groupId | level2: +level1FullCode | level3: +level2FullCode | level4: +level3FullCode
    """
    u = urlparse(api_url)
    url = f"{u.scheme}://{u.netloc}/app/api/region/api/v1/region/level{level}"
    params = {"groupId": group_id}
    if level > 1:
        params[f"level{level - 1}FullCode"] = parent_fullcode

    attempt = 0
    while True:
        __check_stop(instance)
        __sleep_jitter(instance, REGION_LIST_PAUSE, "sebelum GET wilayah", log=False)
        __wait_global_cooldown(instance)
        try:
            resp = __browser_request(
                instance, fpage, "get", url, headers, params, prefix_log
            )
            break
        except BotDetected as e:
            __reauth(instance, fpage, str(e), prefix_log)
        except Exception as e:
            attempt += 1
            if "429" in str(e):
                _RL["cooldown_until"] = max(
                    _RL["cooldown_until"],
                    time.monotonic()
                    + REQUEST_RETRY_BASE_SEC * attempt
                    + COOLDOWN_BUFFER,
                )
            if attempt >= REQUEST_RETRIES:
                raise ValueError(
                    f"Gagal ambil daftar wilayah level{level} (parent {parent_fullcode or '-'}): {str(e)[:100]}"
                )
            wait = min(REQUEST_RETRY_BASE_SEC * (2 ** (attempt - 1)), RETRY_MAX_BACKOFF)
            instance.log_message(
                f"{prefix_log}- GET region gagal ({str(e)[:60]}), retry {attempt}/{REQUEST_RETRIES - 1} dalam {wait:.0f}s",
                "red_tag",
            )
            __sleep(instance, wait)
    data = resp.get("data") if isinstance(resp, dict) else None
    return data if isinstance(data, list) else []


def __post_page(instance, fpage, api_url, payload, headers, start, prefix_log=""):
    """Satu request datatable pada offset `start` (lewat tab Fasih).
    - Transient (429/5xx/timeout): retry REQUEST_RETRIES x dgn backoff + jitter.
    - 429: cooldown global; beruntun >= CONSECUTIVE_429_LIMIT -> ServerUnhealthy.
    - Bot/401/403/405: re-auth (pause, user refresh table, header baru), lalu ulang. Habis jatah -> BotDetected.
    - success=false: retry SUCCESS_FALSE_RETRIES x, habis -> ValueError(message)."""
    if not isinstance(payload, dict):
        raise ValueError(f"payload tidak valid (expected dict, got {type(payload).__name__})")
    p = copy.deepcopy(payload)
    p["start"] = start
    p["length"] = ROW_REQUEST

    sf_attempt = 0
    net_attempt = 0
    while True:
        __check_stop(instance)
        __wait_global_cooldown(instance)
        try:
            resp = __browser_request(
                instance, fpage, "post", api_url, headers, p, prefix_log
            )
        except BotDetected as e:
            __reauth(instance, fpage, str(e), prefix_log)
            continue
        except ServerUnhealthy:
            raise
        except InterruptedError:
            raise
        except Exception as e:
            msg = str(e)
            low = msg.lower()
            if __is_bot_text(msg) or any(m in low for m in REAUTH_MARKERS):
                __reauth(instance, fpage, msg, prefix_log)
                continue
            if not (
                any(m in low for m in TRANSIENT_MARKERS)
                or any(m in low for m in _EXTRA_TRANSIENT)
            ):
                raise
            net_attempt += 1
            if "429" in low:
                _RL["consec_429"] += 1
                if _RL["consec_429"] >= CONSECUTIVE_429_LIMIT:
                    raise ServerUnhealthy(
                        f"{CONSECUTIVE_429_LIMIT}x 429 beruntun, kemungkinan WAF block"
                    )
            if net_attempt >= REQUEST_RETRIES:
                raise
            wait = min(
                REQUEST_RETRY_BASE_SEC * (2 ** (net_attempt - 1)), RETRY_MAX_BACKOFF
            )
            wait += random.uniform(0, wait * 0.3)
            if "429" in low:
                _RL["cooldown_until"] = max(
                    _RL["cooldown_until"], time.monotonic() + wait + COOLDOWN_BUFFER
                )
                wait += COOLDOWN_BUFFER
            instance.log_message(
                f"{prefix_log}- Request gagal ({msg[:80]}), retry {net_attempt}/{REQUEST_RETRIES - 1} dalam {wait:.0f}s",
                "red_tag",
            )
            __sleep(instance, wait)
            continue

        _RL["consec_429"] = 0
        if not isinstance(resp, dict):
            raise ValueError("Respons bukan objek JSON")
        if resp.get("success") in [False, "false"]:
            err = str(resp.get("message") or resp.get("errorMessage") or "")[:150]
            
            # Jika pesan error mengandung "COMPLETED", langsung hentikan tanpa retry
            if "COMPLETED" in err.upper():
                raise ValueError(f"Proses dihentikan (COMPLETED): {err}")

            sf_attempt += 1
            if sf_attempt >= SUCCESS_FALSE_RETRIES:
                raise ValueError(
                    f"success=false setelah {SUCCESS_FALSE_RETRIES}x percobaan: {err}"
                )
            wait = min(
                SUCCESS_FALSE_BASE_SEC * (2 ** (sf_attempt - 1)), RETRY_MAX_BACKOFF
            )
            wait += random.uniform(0, wait * 0.3)
            instance.log_message(
                f"{prefix_log}- success=false ({err}), retry {sf_attempt}/{SUCCESS_FALSE_RETRIES - 1} dalam {wait:.0f}s",
                "red_tag",
            )
            __sleep(instance, wait)
            continue
        return resp



def __collect_pages(
    instance, fpage, api_url, payload, headers, first_resp, page, prefix_log=""
):
    """Ambil semua halaman untuk SATU filter, memakai first_resp (start=0).
    `page` = tab UI (index.html); request dikirim lewat `fpage` (tab Fasih)."""
    rows = list(first_resp.get("searchData", []))
    total = first_resp.get("totalHit", 0)
    start_point = ROW_REQUEST
    pages_done = 1
    while start_point < total:
        __check_stop(instance)
        if page:
            try:
                page.evaluate("document.body.setAttribute('data-status', 'running')")
            except Exception:
                pass
        instance.log_message(
            f"{prefix_log}# Get data next batch, start from: {start_point + 1}..."
        )
        if pages_done % PAGE_BATCH_SIZE == 0:
            __sleep_jitter(
                instance, BATCH_PAUSE, f"jeda panjang tiap {PAGE_BATCH_SIZE} halaman"
            )
        else:
            __sleep_jitter(instance, PAGE_DELAY, "antar halaman", log=False)
        resp_next = __post_page(
            instance, fpage, api_url, payload, headers, start_point, prefix_log
        )
        batch = resp_next.get("searchData", [])
        if not batch:
            instance.log_message(f"{prefix_log}- Data (sudah) kosong, break")
            break
        rows.extend(batch)
        pages_done += 1
        instance.log_message(
            f"{prefix_log}- Berhasil ambil {len(batch)} data. Total: {len(rows)}"
        )
        start_point += ROW_REQUEST
    return rows


def __resolve_start(instance, fpage, api_url, payload, headers, group_id, codes):
    """Tentukan titik awal rekursi.
    - codes diisi user  -> timpa filter wilayah di payload, turun sesuai kode.
    - codes kosong      -> baca region{N}Id dari filter UI, cari fullCode-nya.
    Return (parent_fullcode, level_berikutnya_yang_akan_dipecah). payload dimodifikasi in-place.
    """
    ex = payload.setdefault("assignmentExtraParam", {})
    parent, done = "", 0

    if codes:
        for l in range(1, MAX_REGION_LEVEL + 1):
            ex.pop(f"region{l}Id", None)
        for l, code in enumerate(codes[:MAX_REGION_LEVEL], 1):
            children = __list_region_children(
                instance, fpage, api_url, group_id, l, parent, headers
            )
            picked = __pick_region(children, code)
            if not picked:
                raise ValueError(f"Wilayah '{code}' tidak ditemukan di level {l}")
            ex[f"region{l}Id"] = picked["id"]
            parent, done = picked.get("fullCode") or "", l
            instance.log_message(
                f"# Filter wilayah L{l}: {parent} {picked.get('name')}"
            )
        return parent, done + 1

    for l in range(1, MAX_REGION_LEVEL + 1):
        rid = ex.get(f"region{l}Id")
        if not rid:
            break
        children = __list_region_children(
            instance, fpage, api_url, group_id, l, parent, headers
        )
        picked = next((c for c in children if c.get("id") == rid), None)
        if not picked:
            raise ValueError(
                f"region{l}Id di filter UI tidak cocok dengan daftar level{l}"
            )
        parent, done = picked.get("fullCode") or "", l
    return parent, done + 1


def __short_extra(payload):
    """Ringkas assignmentExtraParam untuk log (nilai UUID dipotong)."""
    ex = payload.get("assignmentExtraParam") or {}
    return {
        k: (str(v)[:8] + ".." if isinstance(v, str) and len(str(v)) > 12 else v)
        for k, v in ex.items()
    }


def __diagnose_empty(instance, fpage, api_url, payload, headers):
    """Dipanggil saat hasil 0 baris: probe tanpa filter wilayah, lalu tambah region1Id, region2Id, ... satu per satu."""
    instance.log_message(
        "# DIAG: extraParam terkirim: " + str(__short_extra(payload)), "red_tag"
    )
    for upto in range(0, MAX_REGION_LEVEL + 1):
        p = copy.deepcopy(payload)
        ex = p.setdefault("assignmentExtraParam", {})
        for l in range(1, MAX_REGION_LEVEL + 1):
            if l > upto:
                ex.pop(f"region{l}Id", None)
        try:
            r = __post_page(instance, fpage, api_url, p, headers, 0, "    ")
            instance.log_message(
                f"# DIAG: filter wilayah sampai L{upto}: totalHit={r.get('totalHit')}, searchData={len(r.get('searchData', []))}",
                "red_tag",
            )
        except Exception as e:
            instance.log_message(
                f"# DIAG: filter sampai L{upto} error: {str(e)[:120]}", "red_tag"
            )
        __sleep_jitter(instance, DIAG_PAUSE, "diagnosa", log=False)


def __region_key(payload):
    ex = payload.get("assignmentExtraParam") or {}
    k = "|".join(
        f"{n}={ex[n]}"
        for n in sorted(ex)
        if n.startswith("region") and n.endswith("Id")
    )
    return k or "ROOT"


def __fetch_by_region_tree(
    instance,
    fpage,
    api_url,
    payload,
    headers,
    group_id,
    level,
    parent_fullcode,
    page,
    label="ROOT",
):
    """Rekursif. `level` = level wilayah yang akan dipakai untuk memecah bila totalHit > batas.
    Wilayah yang sudah ada di checkpoint dilewati (return ([], -1)); tiap wilayah selesai langsung disimpan.
    Return (rows, totalHit)."""
    __check_stop(instance)
    pfx = "  " * (level - 1)
    ck = _RL.get("ckpt")
    key = __region_key(payload)

    if ck and key in ck["done"]:
        instance.log_message(f"{pfx}[{label}] sudah selesai (checkpoint), lewati")
        return [], -1

    first = __post_page(instance, fpage, api_url, payload, headers, 0, pfx)
    total = first.get("totalHit", 0)

    if total <= SERVER_ROW_CAP:
        instance.log_message(f"{pfx}[{label}] {total} baris, ambil langsung")
        rows = (
            __collect_pages(
                instance, fpage, api_url, payload, headers, first, page, pfx
            )
            if total
            else []
        )
        __ckpt_leaf(ck, rows, key)
        return rows, total

    if level > MAX_REGION_LEVEL:
        raise ValueError(
            f"[{label}] masih {total} baris (> {SERVER_ROW_CAP}) sampai level desa. "
            f"Persempit filter wilayah di Fasih."
        )

    children = __list_region_children(
        instance,
        fpage,
        api_url,
        group_id,
        level,
        parent_fullcode,
        headers,
        prefix_log=pfx,
    )
    if not children:
        raise ValueError(
            f"[{label}] {total} baris > {SERVER_ROW_CAP} tapi tidak ada anak wilayah level {level}"
        )

    instance.log_message(
        f"{pfx}[{label}] {total} baris > {SERVER_ROW_CAP}, pecah jadi {len(children)} wilayah level {level}"
    )
    all_rows = []
    for idx, ch in enumerate(children):
        __check_stop(instance)
        child_payload = copy.deepcopy(payload)
        child_payload.setdefault("assignmentExtraParam", {})[f"region{level}Id"] = (
            ch.get("id")
        )
        child_label = f"L{level} {ch.get('fullCode')} {ch.get('name')}"
        rows, ctotal = __fetch_by_region_tree(
            instance,
            fpage,
            api_url,
            child_payload,
            headers,
            group_id,
            level + 1,
            ch.get("fullCode") or "",
            page,
            child_label,
        )
        if ctotal < 0:  # dilewati (sudah di checkpoint): tanpa jeda
            continue
        all_rows.extend(rows)
        instance.log_message(
            f"{pfx}  {child_label}: {len(rows)} baris (kumulatif {len(all_rows)})"
        )
        if idx < len(children) - 1:
            pages_fetched = -(-len(rows) // max(1, ROW_REQUEST))
            extra = min(pages_fetched * REGION_PAUSE_PER_PAGE, REGION_PAUSE_EXTRA_MAX)
            __sleep_jitter(
                instance,
                REGION_PAUSE,
                f"ganti wilayah L{level} (+{extra:.0f}s utk {pages_fetched} hal)",
                extra=extra,
            )
    __ckpt_mark(ck, key)
    return all_rows, total


# ============================================================================
# FUNGSI GET LIST DATA
# ============================================================================


def __get_list_data(instance, namadf, mode="w", sep=",", var=""):
    """Get dataframe dari prelist link fasih untuk dijadikan bahan, kemudian export ke csv juga.
    var: ''                -> perilaku lama (gatekeeper 1000)
         'getall'          -> ambil semua, pecah per wilayah otomatis bila > 1000
         'getall:51,5103'  -> sama, tapi dibatasi prov/kab (fullCode, code, atau nama; pisah koma)
         'getall@<groupId>' atau 'getall@<groupId>:51,5103' -> groupId diisi langsung (lewati deteksi)
    Mode getall punya checkpoint: bila berhenti (bot/error/close browser), jalankan lagi dgn var & filter yang sama
    untuk melanjutkan. File: <namadf>.part.jsonl dan <namadf>.done.json (dihapus otomatis setelah CSV sukses).
    """
    instance.isdone = 0
    _RL["cooldown_until"] = 0.0
    _RL["consec_429"] = 0
    _RL["reauth"] = 0
    _RL["ckpt"] = None
    _RL["hdr_targets"] = []
    page = None
    fpage = None
    ui_page = None
    p_instance = None
    ctx = None
    watcher = None
    try:
        var = "" if var == 1 else var
        var_str = var.strip() if isinstance(var, str) else ""
        var_low = var_str.lower()
        test_mode = var_low == "test" or var_low.startswith("test:")
        test_delay = 5.0
        if var_low.startswith("test:"):
            raw_sec = var_str.split(":", 1)[1].strip()
            try:
                test_delay = max(0.0, float(raw_sec))
            except ValueError:
                test_delay = 5.0
        getall, group_id_var, codes = __parse_var(var)
        p_instance, ctx, page = __get_playwright_page()  # konek ke playwr
        target_url = "https://fasih-sm.bps.go.id/app/api/analytic/api/v2/assignment/datatable-all-user-survey-periode"
        _RL["target_url"] = target_url

        group_box = {"id": ""}
        if getall and not group_id_var:
            group_box, watcher = __watch_group_id(page)
            instance.log_message(
                "# Mode GETALL. Klik salah satu level wilayah (mis. provinsi) dulu, lalu klik refresh table di atas table kanan (bukan refresh page)",
                "orange_tag",
            )
        elif getall:
            instance.log_message(
                "# Mode GETALL (groupId dari var). Klik refresh table di atas table kanan (bukan refresh page)",
                "orange_tag",
            )
        else:
            instance.log_message(
                "# Silakan klik tombol refresh table di atas table kanan (bukan refresh page)",
                "orange_tag",
            )

        if test_mode:
            # target_url = 'https://www.google.com'
            target_url = 'http://127.0.0.1:8000/mock/datatable'
            instance.log_message(
                f"# Mode TEST aktif ({test_delay:g}s): try request google/local server.",
                "green_tag",
            )
        res = __get_headers(
            page, target_url=target_url, reload=False, exclude_suffix="-aggregation"
        )
        if not res:
            raise RuntimeError(
                "__get_headers mengembalikan None (cek override/wrapper atau request tidak tertangkap)."
            )
        captured_req, api_url, api_payload, api_headers = res
        instance.log_message(f"# Captured API URL: {api_url}")

        # lepas listener
        if watcher:
            try:
                page.remove_listener("request", watcher)
            except Exception:
                pass

        # Tab asli (`page`) = tab Fasih: sudah lolos F5 + login, dipakai untuk semua fetch & re-auth.
        # Tab baru = tab UI (index.html), supaya tab Fasih tidak pernah pindah dari origin Fasih.
        fpage = page
        _RL["fasih_url"] = page.url
        try:
            ui_page = __open_ui_tab(instance, ctx, "running", front=True, back_to=page)
        except Exception as e:
            ui_page = None
            instance.log_message(
                f"# Tab UI gagal dibuka ({str(e)[:100]}), lanjut tanpa UI", "red_tag"
            )
        _RL["hdr_targets"] = [(api_headers, lambda h: dict(h))]
        instance.log_message(
            "# Tab Fasih dipakai untuk request. Tab UI dibuka terpisah."
        )

        
        # first load (start=0) dengan filter UI
        base_payload = copy.deepcopy(api_payload)
        # instance.log_message(f'Payload: {json.dumps(base_payload)[:200]}')
        __check_stop(instance)
        resp = __post_page(instance, fpage, api_url, api_payload, api_headers, 0)
        # instance.log_message(f'Response: {json.dumps(resp)[:200]}')
        # try request api like
        if test_mode and 'google.com' in target_url:
            if test_delay > 0:
                __sleep_jitter(
                    instance,
                    (test_delay * 0.8, test_delay * 1.2),
                    f"mode test ~{test_delay:g}s",
                )
            instance.log_message(f"Response: {resp[:400]}")
            return
        total_hit = resp.get("totalHit", 0)
        instance.log_message(f"# Total data terdeteksi: {total_hit}")

        use_tree = getall and (bool(codes) or total_hit > SERVER_ROW_CAP)

        if not getall and total_hit > SERVER_ROW_CAP:  # gatekeeper lama
            instance.log_message(
                f"ERROR: Total data ({total_hit}) melebihi batas {SERVER_ROW_CAP}!",
                "red_tag",
            )
            raise ValueError(
                "Silakan perkecil kriteria wilayah filter Anda di Fasih terlebih dahulu, atau pakai mode getall."
            )

        if use_tree:
            group_id = group_id_var or __find_group_id(base_payload) or group_box["id"]
            if not group_id:
                ex_keys = list((base_payload.get("assignmentExtraParam") or {}).keys())
                instance.log_message(
                    f"# groupId tidak ketemu. Key payload: {list(base_payload.keys())}; key extraParam: {ex_keys}",
                    "red_tag",
                )
                raise ValueError(
                    "groupId tidak terdeteksi. Isi lewat var 'getall@<groupId>' atau klik level wilayah dulu sebelum refresh table."
                )
            instance.log_message(
                f"# Mulai pemecahan per wilayah (groupId: {group_id[:8]}...)"
            )
            instance.log_message(
                f"# Filter UI awal: totalHit={total_hit}, extraParam={__short_extra(base_payload)}"
            )
            region_headers = __region_headers(api_headers)
            _RL["hdr_targets"].append((region_headers, __region_headers))
            parent_fc, start_level = __resolve_start(
                instance, fpage, api_url, base_payload, region_headers, group_id, codes
            )

            # checkpoint: signature = file + var + filter wilayah efektif
            sig = json.dumps(
                {
                    "f": os.path.basename(namadf),
                    "var": var,
                    "ex": base_payload.get("assignmentExtraParam") or {},
                },
                sort_keys=True,
                default=str,
            )
            resume_rows, done_set = __ckpt_load(instance, namadf, sig)
            _RL["ckpt"] = {"namadf": namadf, "sig": sig, "done": done_set}
            __ckpt_flush(_RL["ckpt"])

            new_rows, expected = __fetch_by_region_tree(
                instance,
                fpage,
                api_url,
                base_payload,
                api_headers,
                group_id,
                start_level,
                parent_fc,
                ui_page,
            )
            master_data_list = resume_rows + new_rows
            if not master_data_list:
                __diagnose_empty(instance, fpage, api_url, base_payload, api_headers)
            master_data_list, dups = __dedup_rows(master_data_list)
            instance.log_message(
                f"# Gabungan: {len(master_data_list)} baris unik (duplikat dibuang: {dups}), total server: {expected if expected >= 0 else 'n/a (resume)'}"
            )
            if expected >= 0 and len(master_data_list) < expected:
                instance.log_message(
                    f"WARNING: hasil ({len(master_data_list)}) < total server ({expected}). Ada baris di luar pembagian wilayah?",
                    "red_tag",
                )
        else:
            master_data_list = __collect_pages(
                instance, fpage, api_url, api_payload, api_headers, resp, ui_page
            )

        if master_data_list:
            df = pd.DataFrame(master_data_list)
            listcol = [
                "id",
                "surveyPeriodId",
                "codeIdentity",
                "assignmentStatusId",
                "assignmentStatusAlias",
                "data1",
                "data2",
                "data3",
                "data4",
                "data5",
                "data6",
                "data7",
                "data8",
                "data9",
                "data10",
                "dateCreated",
                "isActive",
                "currentUserUsername",
                "lockedByUser",
                "lockedByAnother",
            ]
            df = df[[c for c in listcol if c in df.columns]]
            df["link"] = (
                "https://fasih-sm.bps.go.id/app/assignment/"
                + df["surveyPeriodId"].astype(str)
                + "/"
                + df["id"].astype(str)
            )
            df.insert(
                0,
                "scraped_at",
                f"{(n := datetime.now()).month}/{n.day}/{n.year} {n.hour}:{n.minute:02d}",
            )

            if mode == "w":
                df.to_csv(namadf, index=False, sep=sep, mode="w")
            elif mode == "a":
                df.to_csv(namadf, index=False, sep=sep, mode="a", header=False)

            with open(namadf, "r", encoding="utf-8", errors="replace", newline="") as file:
                reader = csv.reader(file)
                jml_brs = len(list(reader)) - 1  # minus header
            __ckpt_clear(namadf)  # CSV final sukses -> checkpoint tidak diperlukan lagi
            instance.log_message(
                f"Done. List saved to '{namadf}'. Total baris: {jml_brs}", "green_tag"
            )
        else:
            instance.log_message("Tidak ada data yang berhasil dikumpulkan.", "red_tag")
            return None

    except (BotDetected, ServerUnhealthy) as e:
        instance.log_message(
            f"# BERHENTI: {e}. Progress tersimpan di checkpoint. "
            f"Login ulang lalu jalankan lagi dengan var & filter yang sama untuk melanjutkan.",
            "red_tag",
        )
    except Exception as e:
        import sys

        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(
            f"# Terjadi error di thread getlistdata on line: {str(exc_tb.tb_lineno)} {str(e).split('Stacktrace:')[0]} ",
            "red_tag",
        )
    finally:
        time.sleep(1)
        isdone(instance, page=ui_page, output=True, navigate_ui=ui_page is not None, ctx=ctx)
        instance.isdone = 1
        try:
            p_instance.stop()
            instance.log_message("Koneksi Playwright di thread ditutup.")
        except (NameError, AttributeError):
            pass


# =====================================================================
# FUNC CORE
# =====================================================================


# Function penunjang approv (and get data)
def __run_api_request(
    instance,
    context,
    method,
    target_url,
    target_id,
    msg="",
    payload=None,
    filename="data_survey.json",
    headers="",
    prefix_log="",
):
    """
    Fungsi tunggal untuk menangani GET dan POST request ke API BPS. Method: 'GET', 'GET2' atau 'POST'. 'GET' untuk Query Parameter (?assignmentId=123), 'GET2' untuk id di dalam URL path (/api/data/123)
    """
    log_message = instance.log_message
    try:
        method = method.upper()
        msg = method if msg == "" else msg

        # 1. AMBIL COOKIE CSRF (Dipakai bersama)
        csrf_token = ""
        for cookie in context.cookies():
            if cookie["name"] == "XSRF-TOKEN":
                csrf_token = unquote(cookie["value"])
                break

        # 2. SELEKSI HEADERS BERDASARKAN METHOD
        if headers == "":
            headers = {"X-XSRF-TOKEN": csrf_token, "Referer": "https://bps.go.id"}
            if method == "POST":
                headers["Content-Type"] = "application/json"

        log_message(f"{prefix_log}- Try {msg} request...")

        # 3. EKSEKUSI REQUEST (GET vs POST)
        if method == "POST":
            # Jika payload tidak diisi manual, buat payload default approval
            if not payload:
                status_approv = "false" if "revoke" in target_url else "true"
                payload = {
                    "assignmentId": target_id,
                    "statusApproval": status_approv,
                    "comment": '""',
                }
            response = context.request.post(
                target_url, headers=headers, data=payload, timeout=TIMEOUT_REQUEST
            )
        elif method == "PUT":
            # Jika payload tidak diisi manual, buat dictionary datanya
            if not payload:
                payload = {"id": target_id, "jenis": "3", "kegiatan": "lorem ipsum"}
            # Menggunakan params=payload agar otomatis diubah menjadi "id=123&jenis=3&kegiatan=lorem%20ipsum"
            response = context.request.put(
                target_url, headers=headers, params=payload, timeout=TIMEOUT_REQUEST
            )
        elif method == "GET":
            # Jika target_id dimasukkan sebagai Query Parameter (?assignmentId=123)
            if not payload:
                payload = {"assignmentId": target_id}
            response = context.request.get(
                target_url, headers=headers, params=payload, timeout=TIMEOUT_REQUEST
            )  # ====== gaperlukah payload di GET? next
        elif method == "GET2":
            # Jika ID dimasukkan langsung di dalam URL path (misal: /api/data/123)
            url_with_id = f"{target_url}/{target_id}"
            response = context.request.get(
                url_with_id, headers=headers, timeout=TIMEOUT_REQUEST
            )

        else:
            log_message(f"{prefix_log}- Method {method} tidak didukung.")
            return None

        # 4. HANDLE RESPONSE (Dipakai bersama)
        if response.ok:
            raw_text = response.text()

            # Cek jika server membalas body kosong
            if not raw_text or not raw_text.strip():
                log_message(
                    f"{prefix_log}- Warning: {method} status {response.status} tapi body kosong!",
                    "red_tag",
                )
                return None

            try:
                response_json = json.loads(raw_text)
            except json.JSONDecodeError:
                # Cetak 200 karakter pertama untuk melihat isi asli dari server (misal HTML login)
                preview = raw_text[:200].replace("\n", " ")
                log_message(
                    f"{prefix_log}- Gagal parse JSON! Isi asli: {preview}", "red_tag"
                )
                return None

            log_message(f"{prefix_log}- {msg} success!")

            # Jika GET, simpan ke file JSON
            if method == "GET":
                with open(filename, "w", encoding="utf-8") as f:
                    json.dump(response_json, f, indent=4, ensure_ascii=False)

            return response_json
        else:
            log_message(
                f"{prefix_log}- {method} Gagal! Status: {response.status} - {response.text()}"
            )
            return None

    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()

        log_message(
            f"{prefix_log}- Error pada {method} request on line {str(exc_tb.tb_lineno)}: {str(e).split('Call log:')[0]}"
        )
        return None


# Function penunjang get header utk diinject
def __get_headers(page, target_url, reload=True, instance=None, exclude_suffix=None):
    """Get Header with reload, target_url adalah url expected after page reload. Jika ga reload, target_url adalah url yg diexpect ketika user trigger sesuatu dalam rentang 1 menit/TIMEOUT_REQ"""

    def _match_url(url):
        if target_url not in url:
            return False
        if exclude_suffix:
            clean = url.split("?", 1)[0].rstrip("/")
            if clean.endswith(exclude_suffix):
                return False
        return True

    captured_req = []

    # dipindah dari blok else, dipakai kedua jalur
    stop_evt = getattr(instance, "stop_event", None)
    if stop_evt is None:
        import inspect

        fr = inspect.currentframe()
        try:
            while fr is not None:
                inst = fr.f_locals.get("instance")
                if inst is not None and hasattr(inst, "stop_event"):
                    stop_evt = inst.stop_event
                    break
                fr = fr.f_back
        finally:
            del fr

    if reload:
        def request_handler(request):
            if _match_url(request.url):
                captured_req.append(request)

        def _check_stop():
            if stop_evt is not None and stop_evt.is_set():
                raise InterruptedError("Process stopped by user.")

        _check_stop()
        page.on("request", request_handler)
        try:
            page.reload(wait_until="commit")
            deadline = time.monotonic() + (TIMEOUT_REQUEST / 1000.0)
            while True:
                _check_stop()
                try:
                    page.wait_for_load_state("networkidle", timeout=500)  # get semua req dlu
                    break
                except PlaywrightTimeoutError:
                    if time.monotonic() >= deadline:
                        raise
            _check_stop()
        finally:
            page.remove_listener("request", request_handler)  # remove listener save memori

        if not captured_req:
            raise ValueError(f"No Match Request sent. Target: {target_url}")
        captured_req = captured_req[-1]

    else:
        matched = []

        def _on_req(request):
            try:
                if _match_url(request.url):
                    matched.append(request)
            except Exception:
                pass

        page.on("request", _on_req)
        try:
            deadline = time.monotonic() + (TIMEOUT_REQUEST / 1000.0)
            while not matched:
                if stop_evt is not None and stop_evt.is_set():
                    raise InterruptedError("Process stopped by user.")
                if time.monotonic() >= deadline:
                    raise PlaywrightTimeoutError(
                        f"Timeout {TIMEOUT_REQUEST}ms menunggu request: {target_url}"
                    )
                try:
                    page.wait_for_timeout(250)
                except Exception:
                    time.sleep(0.25)
        finally:
            try:
                page.remove_listener("request", _on_req)
            except Exception:
                pass
        if not matched:
            raise ValueError("No Match Request sent")
        captured_req = matched[-1]

    api_url = captured_req.url

    # payload
    api_payload = None
    if captured_req.post_data:
        try:
            api_payload = json.loads(captured_req.post_data)
        except json.JSONDecodeError:
            api_payload = captured_req.post_data

    # headers (all_headers = lengkap: sec-ch-ua, sec-fetch-*, dll; key sudah lowercase)
    api_headers = dict(captured_req.all_headers())
    drop = {
        ":authority",
        ":method",
        ":path",
        ":scheme",
        "content-length",
        "host",
        "cookie",  # cookie diurus context.request
    }
    for key in drop:
        api_headers.pop(key, None)

    # csrf token refresh (lowercase key, hapus varian lama)
    csrf_token = ""
    for cookie in page.context.cookies():
        if cookie["name"] == "XSRF-TOKEN":
            csrf_token = unquote(cookie["value"])
            break
    if csrf_token:
        for k in [k for k in api_headers if k.lower() == "x-xsrf-token"]:
            api_headers.pop(k)
        api_headers["x-xsrf-token"] = csrf_token

    return captured_req, api_url, api_payload, api_headers


# read csv penunjang mainfunc
def __read_csv_dflist(instance, filename, sep, kolwjb, err_msg, sheet_if_xlsx=None):
    """Baca csv jadi dflist + cek kolom wajib. Return (df, dflist, lendf), atau (None,None,None) kalau gagal"""
    try:
        if sheet_if_xlsx is not None:
            df = pd.read_excel(filename, sheet_name=sheet_if_xlsx)
        else:
            df = pd.read_csv(filename, sep=sep)
        df = df.astype(str)
        if "status_work" not in df.columns:
            df["status_work"] = ""
        if not kolwjb.issubset(df.columns):
            raise ValueError(err_msg)
        lendf = len(df)
        dflist = df.to_dict(orient="records")
        return df, dflist, lendf
    except Exception as e:
        instance.log_message(f"ERROR: {e}", tag="red_tag")
        instance.isdone = 1
        return None, None, None


# finally cleanup penunjang mainfunc
def __cleanup_worker(instance, page, p_instance, remove_tmpfile=False, ctx=None):
    """Cleanup akhir: hapus temp file (opsional), isdone, tutup playwright"""
    if remove_tmpfile:
        try:
            instance.log_message("Removing temporary file")
            os.remove("data_survey.json")
        except Exception:
            instance.log_message("Ups, File emang gada")
    isdone(instance, page=page, output=True, navigate_ui=page is not None, ctx=ctx)
    try:
        p_instance.stop()
        instance.log_message("Koneksi Playwright di thread ditutup.")
    except NameError:
        pass


# =====================================================================
# FUNC PENUNJANG MAINFUNC (lock & counter global)
# =====================================================================
# Lock untuk mengamankan penulisan dari beberapa thread sekaligus
csv_lock = threading.Lock()
tab_lock = threading.Lock()
log_lock = threading.Lock()
hitapi_counter_lock = threading.Lock()
rl_lock = threading.Lock()
worker_resume_on_none = threading.Event()
worker_resume_on_none.set()  # True = jalan, False = pause, butuh refresh
worker_resume_on_jeda = threading.Event()
worker_resume_on_jeda.set()  # True = jalan, False = pause, jeda berkala
worker_abort = threading.Event()  # set bila ServerUnhealthy -> hentikan semua
global_hitapi_counter = 0
global_hitretry = 0


def __reset_worker_state(site_url=None):
    """Reset state anti-bot untuk run baru (dipakai __mainfunc dan kiap_addkeg)."""
    global global_hitapi_counter
    worker_abort.clear()
    worker_resume_on_none.set()
    worker_resume_on_jeda.set()
    _RL["cooldown_until"] = 0.0
    _RL["consec_429"] = 0
    if site_url:
        _RL["fasih_url"] = site_url
    global_hitapi_counter = 0


def __find_site_tab(ctx, url):
    """Cari tab yang origin-nya sama dengan `url` (Fasih/Kipapp) di context browser."""
    host = urlparse(url).netloc
    for pg in ctx.pages:
        try:
            if urlparse(pg.url).netloc == host:
                return pg
        except Exception:
            continue
    raise ValueError(
        f"Tab {host} tidak ditemukan di browser. Jangan tutup tab Fasih/Kipapp."
    )


def __build_req(method, target_url, target_id, payload):
    """Padanan logika default __run_api_request. Return (http_method, url, payload)."""
    m = method.upper()
    if m == "POST":
        if not payload:
            payload = {
                "assignmentId": target_id,
                "statusApproval": "false" if "revoke" in target_url else "true",
                "comment": '""',
            }
        return "POST", target_url, payload
    if m == "PUT":
        if not payload:
            payload = {"id": target_id, "jenis": "3", "kegiatan": "lorem ipsum"}
        return "PUT", target_url, payload
    if m == "GET":
        if not payload:
            payload = {"assignmentId": target_id}
        return "GET", target_url, payload
    if m == "GET2":
        return "GET", f"{target_url}/{target_id}", None
    raise ValueError(f"Method {method} tidak didukung")


def __request_refresh(instance=None):
    """Minta parent re-auth, worker ini ikut menunggu (tetap responsif ke tombol stop)."""
    worker_resume_on_none.clear()
    while not worker_resume_on_none.wait(1.0):
        if instance:
            __check_stop(instance)


def __pace_before_request(instance):
    """Dipanggil SEBELUM tiap hit API. Tunggu refresh/jeda/cooldown, hitung hit,
    dan bila kelipatan tertentu -> SEMUA worker rehat (acak)."""
    global global_hitapi_counter
    worker_resume_on_none.wait()
    worker_resume_on_jeda.wait()
    if worker_abort.is_set():
        raise ServerUnhealthy("Dibatalkan: server tidak sehat / kena block")

    left = _RL["cooldown_until"] - time.monotonic()
    if left > 0:
        instance.log_message(f"  ~ cooldown 429 aktif, tunggu {left:.0f}s")
        __sleep(instance, left)

    pause_rng = None
    with hitapi_counter_lock:
        global_hitapi_counter += 1
        n = global_hitapi_counter
        if n % BIG_PAUSE_EVERY == 0:
            pause_rng = BIG_PAUSE
        elif n % HIT_PAUSE_EVERY == 0:
            pause_rng = HIT_PAUSE
        if pause_rng:
            worker_resume_on_jeda.clear()  # worker lain berhenti di wait() di atas

    if pause_rng:
        t = random.uniform(*pause_rng)
        try:
            instance.log_message(f"Udah hit: {n}, rehat dulu {t:.0f}s...", "green_tag")
            instance.log_message("Bisa clear log biar ga berat...", "green_tag")
            getrandomcat(instance)
            __sleep(instance, t)
        finally:
            worker_resume_on_jeda.set()


def __api_call_safe(instance, logger, ctx, prefix_log="", **kw):
    """Pembungkus semua request worker (lewat fetch di tab situs):
    - pace sebelum hit
    - transient (429/5xx/timeout): retry backoff+jitter; 429 -> cooldown global
    - 429 beruntun >= CONSECUTIVE_429_LIMIT -> ServerUnhealthy (stop semua)
    - bot/401/403/405/non-JSON: minta re-auth ke parent, lalu ULANGI request yg sama (maks BOT_RETRIES)
    - success=false: retry SUCCESS_FALSE_RETRIES x, habis -> ValueError(message)"""
    http, url, body = __build_req(
        kw["method"], kw["target_url"], kw.get("target_id"), kw.get("payload")
    )
    headers = kw.get("headers")
    is_get = kw["method"].upper() in ("GET", "GET2")
    filename = kw.get("filename", "data_survey.json")

    net_attempt = 0
    sf_attempt = 0
    bot_attempt = 0
    while True:
        __check_stop(instance)
        __pace_before_request(instance)
        fpage = __find_site_tab(ctx, url)
        try:
            resp = __browser_request(
                logger, fpage, http, url, headers, body, prefix_log
            )
        except BotDetected as e:
            bot_attempt += 1
            if bot_attempt > BOT_RETRIES:
                raise ValueError(f"Session ditolak server: {str(e)[:150]}")
            logger.log_message(
                f"{prefix_log}- Bot terdeteksi, minta re-auth ({bot_attempt}/{BOT_RETRIES})...",
                "red_tag",
            )
            __request_refresh(instance)
            continue
        except ServerUnhealthy:
            raise
        except Exception as e:
            msg = str(e).split("Stacktrace:")[0]
            low = msg.lower()
            if __is_bot_text(msg) or any(m in low for m in REAUTH_MARKERS):
                bot_attempt += 1
                if bot_attempt > BOT_RETRIES:
                    raise ValueError(f"Session ditolak server: {msg[:150]}")
                __request_refresh(instance)
                continue
            if not (
                any(m in low for m in TRANSIENT_MARKERS)
                or any(m in low for m in _EXTRA_TRANSIENT)
            ):
                raise
            net_attempt += 1
            is429 = "429" in low
            if is429:
                with rl_lock:
                    _RL["consec_429"] += 1
                    c429 = _RL["consec_429"]
                if c429 >= CONSECUTIVE_429_LIMIT:
                    worker_abort.set()
                    raise ServerUnhealthy(
                        f"{CONSECUTIVE_429_LIMIT}x 429 beruntun, kemungkinan WAF block"
                    )
            if net_attempt >= REQUEST_RETRIES:
                raise
            wait = min(
                REQUEST_RETRY_BASE_SEC * (2 ** (net_attempt - 1)), RETRY_MAX_BACKOFF
            )
            wait += random.uniform(0, wait * 0.3)
            if is429:
                with rl_lock:
                    _RL["cooldown_until"] = max(
                        _RL["cooldown_until"], time.monotonic() + wait + COOLDOWN_BUFFER
                    )
            logger.log_message(
                f"{prefix_log}- Request gagal ({msg[:80]}), retry {net_attempt}/{REQUEST_RETRIES - 1} dalam {wait:.0f}s",
                "red_tag",
            )
            __sleep(instance, wait)
            continue

        with rl_lock:
            _RL["consec_429"] = 0
        if isinstance(resp, dict) and resp.get("success") in [False, "false"]:
            sf_attempt += 1
            err = str(resp.get("message") or "")[:150]
            # Jika pesan error mengandung "COMPLETED", langsung hentikan tanpa retry
            if "COMPLETED" in err.upper():
                raise ValueError(f"Proses dihentikan (COMPLETED): {err}")
            
            if sf_attempt >= SUCCESS_FALSE_RETRIES:
                raise ValueError(
                    f"success=false setelah {SUCCESS_FALSE_RETRIES}x percobaan: {err}"
                )
            wait = min(
                SUCCESS_FALSE_BASE_SEC * (2 ** (sf_attempt - 1)), RETRY_MAX_BACKOFF
            )
            wait += random.uniform(0, wait * 0.3)
            logger.log_message(
                f"{prefix_log}- success=false ({err}), retry {sf_attempt}/{SUCCESS_FALSE_RETRIES - 1} dalam {wait:.0f}s",
                "red_tag",
            )
            __sleep(instance, wait)
            continue

        if is_get:  # perilaku lama: hasil GET disimpan ke file (dibaca func())
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(resp, f, indent=4, ensure_ascii=False)
        return resp


# Function penunjang process per row
def __row_mainfunc(
    i,
    instance,
    lendf,
    dflist,
    idlog,
    filename,
    func,
    api_headers,
    cekapprov,
    idwork,
    cdp_url,
    single=False,
    method="get",
    target_url=None,
    payload=None,
):
    __check_stop(instance)
    log_msg_list = []

    def log_local(message, tag=None):
        log_msg_list.append((message, tag))

    class LogWrapper:
        stop_event = instance.stop_event  # tambahan
        def log_message(self, msg, tag=None):
            log_local(msg, tag)

    local_logger = LogWrapper()

    err_msg = "Belum diproses"  # default; jadi None bila sukses

    with sync_playwright() as p_instance:
        ctx = None
        try:
            __check_stop(instance)
            # 0. CEK DAH APPROVED LOM
            if dflist[i]["status_work"] in [True, "True"]:
                log_local(
                    f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Approv'd, skip"
                )
                err_msg = None
                return

            # Stagger: sekali per worker thread, biar 3 tab ga nembak bareng
            if not getattr(_tl, "staggered", False):
                _tl.staggered = True
                __sleep(instance, random.uniform(*WORKER_STAGGER))

            # 1. CONNECT CONTEXT
            with tab_lock:
                browser = p_instance.chromium.connect_over_cdp(cdp_url)
                ctx = browser.contexts[0]
                time.sleep(0.2)  # Jeda mikro agar websocket browser stabil

            __check_stop(instance)
            # 2. FUNCTION TAMBAHAN HERE
            target_id = dflist[i]["id"]
            if func:
                try:
                    base_url = "https://fasih-sm.bps.go.id/app/api/assignment-general/api/assignment/get-by-assignment-id"
                    __api_call_safe(
                        instance,
                        local_logger,
                        ctx,
                        method=method,
                        target_url=base_url,
                        target_id=target_id,
                        msg=f"GetData-row-{i}",
                        headers=api_headers,
                        prefix_log=f"[tab:{idwork}] ",
                    )

                    # get a dict value per row from web (init dict from func)
                    resultDict = func()

                    for key, value in resultDict.items():
                        if "err" in key.lower():
                            log_local(f"Ada error dengan value: {value}")
                            raise ValueError(f"Ada error dengan value: {value}")

                    dflist[i].update(resultDict)
                    __sleep(instance, random.uniform(*ROW_DELAY))

                except ValueError as e:
                    err_msg = str(e).split("Stacktrace:")[0]
                    log_local(
                        f"# Terjadi error on GetData [tab:{idwork}] on id: {target_id} ({err_msg})",
                        "red_tag",
                    )
                    log_local(err_msg, "red_tag")
                    return

            # 3. PROSES APPROVE / REJECT
            # if cekapprov != False:
            if cekapprov in (True, 'Reject'):
                try:
                    if cekapprov == True:
                        payload = {
                            "assignmentId": target_id,
                            "statusApproval": "true",
                            "comment": '""',
                        }
                        msg = f"Approving-row-{i}"

                    elif cekapprov == "Reject":
                        target_url = f"https://fasih-sm.bps.go.id/app/api/assignment-approval/api/v2/get-button-approval?assignmentId={target_id}"
                        response = __api_call_safe(
                            instance,
                            local_logger,
                            ctx,
                            method="post",
                            target_url=target_url,
                            target_id=target_id,
                            msg=f"Cek-status-row-{i}",
                            payload={},
                            headers=api_headers,
                            prefix_log=f"[tab:{idwork}] ",
                        )
                        __sleep(instance, random.uniform(*STEP_DELAY))

                        if response["data"] >= 2:  # Sudah diapprove pengawas
                            target_url = "https://fasih-sm.bps.go.id/app/api/assignment-approval/api/v2/revoke-approval"  # Revoke
                            response = __api_call_safe(
                                instance,
                                local_logger,
                                ctx,
                                method="post",
                                target_url=target_url,
                                target_id=target_id,
                                msg=f"Revoking-row-{i}",
                                headers=api_headers,
                                prefix_log=f"[tab:{idwork}] ",
                            )
                            __sleep(instance, random.uniform(*STEP_DELAY))
                        elif response["data"] == 1:
                            pass
                        else:
                            raise ValueError(
                                f"{response['message']} - Error code {response['errorCode']}"
                            )

                        payload = {
                            "assignmentId": target_id,
                            "statusApproval": "false",
                            "comment": '""',
                        }
                        msg = f"Rejecting-row-{i}"

                    # reject or approv
                    target_url = "https://fasih-sm.bps.go.id/app/api/assignment-approval/api/v2/approval"
                    __api_call_safe(
                        instance,
                        local_logger,
                        ctx,
                        method="post",
                        target_url=target_url,
                        target_id=target_id,
                        msg=msg,
                        payload=payload,
                        headers=api_headers,
                        prefix_log=f"[tab:{idwork}] ",
                    )

                    __sleep(instance, random.uniform(*ROW_DELAY))

                except ServerUnhealthy:
                    raise
                except Exception as e:
                    err_msg = str(e).split("Stacktrace:")[0]
                    log_local(
                        f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Skip gabisa approv"
                    )
                    log_local(f"Error approv {e}", "red_tag")
                    return

            # 4. JIKA GADA APA APA
            if not cekapprov and not func and not single:  # ga approv ga get data juga
                log_local("NGAPAIN BRUH?", "red_tag")
                return
            elif single:
                try:
                    __api_call_safe(
                        instance,
                        local_logger,
                        ctx,
                        method=method,
                        target_url=target_url,
                        target_id=target_id,
                        msg=f"Do-row-{i}",
                        headers=api_headers,
                        payload=payload,
                        prefix_log=f"[tab:{idwork}] ",
                    )
                    __sleep(instance, random.uniform(*ROW_DELAY))

                except ValueError as e:
                    err_msg = str(e).split("Stacktrace:")[0]
                    log_local(
                        f"# Terjadi error on GetData [tab:{idwork}] on id: {target_id} ({err_msg})",
                        "red_tag",
                    )
                    log_local(err_msg, "red_tag")
                    return
            # else: pace sudah ada di dalam __api_call_safe, tidak perlu lagi di sini

            # 5. END RESULT IF SUCCESS
            err_msg = None

        except Exception as e:
            exc_type, exc_obj, exc_tb = sys.exc_info()
            err_msg = str(e).split("Stacktrace:")[0]
            log_local(
                f"# Terjadi error process row on line: {str(exc_tb.tb_lineno)} ({err_msg})",
                "red_tag",
            )
            log_local(err_msg + "\n", "red_tag")

        finally:
            with log_lock:
                log_local(
                    f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Done"
                )
                for msg, tag in log_msg_list:
                    instance.log_message(msg, tag)
            dflist[i]["status_work"] = err_msg if err_msg else True
            with csv_lock:
                dfbaru = pd.DataFrame(dflist)
                dfbaru.to_csv(filename, index=False, sep=instance.pilsep.get())
            time.sleep(0.2)


# row parent dari row_mainfunc
def __row_parent_worker(
    instance,
    futures,
    page,
    api_headers=None,
    reauth_url="https://fasih-sm.bps.go.id/app/",
):
    """Loop monitoring worker. `page` = tab situs (Fasih/Kipapp), BUKAN tab UI.
    Saat worker minta re-auth: user selesaikan challenge/login di tab itu lalu klik refresh table;
    header baru ditangkap dan dimasukkan in-place ke api_headers."""
    from concurrent.futures import wait, FIRST_COMPLETED

    global global_hitapi_counter
    curr_retry = 0
    while True:
        if worker_abort.is_set():
            instance.log_message(
                "Server tidak sehat / kena block (429 beruntun). Menghentikan worker...",
                "red_tag",
            )
            for f in futures:
                f.cancel()
            worker_resume_on_none.set()
            worker_resume_on_jeda.set()
            break

        if instance.stop_event.is_set() or curr_retry >= MAX_RETRY:
            if curr_retry >= MAX_RETRY:
                instance.log_message(
                    f"Sudah melebihi maksimal retry error ({MAX_RETRY})"
                )
            instance.log_message("Menghentikan seluruh antrean worker...", "red_tag")
            for f in futures:
                f.cancel()
            worker_resume_on_none.set()  # lepas worker yang menunggu
            worker_resume_on_jeda.set()
            break

        if not worker_resume_on_none.is_set():
            curr_retry += 1
            instance.log_message(
                f"Worker kena bot/None ({curr_retry}/{MAX_RETRY}). Buka TAB situs (Fasih/Kipapp), "
                f"selesaikan challenge/login bila ada, lalu klik refresh table.",
                "red_tag",
            )
            try:
                try:
                    page.bring_to_front()
                except Exception:
                    pass
                _, _, _, new_h = __get_headers(
                    page, target_url=reauth_url, reload=False
                )
                if isinstance(api_headers, dict):
                    api_headers.clear()
                    api_headers.update(new_h)
                instance.log_message("Re-auth OK. Melanjutkan worker...", "green_tag")
                time.sleep(random.uniform(*REFRESH_PAUSE))
            except Exception as e:
                instance.log_message(
                    f"Re-auth gagal/timeout: {str(e).split('Call log:')[0][:100]}",
                    "red_tag",
                )
            finally:
                worker_resume_on_none.set()

        time.sleep(random.uniform(0.5, 0.9))
        done, not_done = wait(futures, timeout=1.5, return_when=FIRST_COMPLETED)
        if len(not_done) == 0:
            global_hitapi_counter = 0
            break


# ============================================================================
# FUNGSI MAIN FUNC
# ============================================================================
# Function approv (and get data)
def __mainfunc(
    instance,
    filename,
    cekapprov,
    target_rows,
    is_single,
    func=None,
    sep=",",
    idlog="codeIdentity",
):
    """Get data dari Fasih. Tab Fasih = tab asli, UI index.html = tab baru."""
    instance.isdone = 0
    __reset_worker_state()

    # 1. Baca csv dulu
    kolwjb = {idlog, "id"}
    df, dflist, lendf = __read_csv_dflist(
        instance,
        filename,
        sep,
        kolwjb,
        f"Kolom '{idlog}' tidak ditemukan di csv, silakan update dulu",
    )
    if dflist is None:
        return

    p_instance = page = ui_page = ctx = None
    try:
        # 2. Baru connect playwright
        p_instance, ctx, page = __get_playwright_page()
        target_url = "https://fasih-sm.bps.go.id/app/"
        instance.log_message(
            "# Silakan klik tombol refresh table di atas table kanan (bukan refresh page)",
            "orange_tag",
        )
        captured_req, api_url, api_payload, api_headers = __get_headers(
            page, target_url=target_url, reload=False
        )
        time.sleep(1)

        # Tab Fasih tetap di Fasih. UI di tab baru.
        _RL["fasih_url"] = page.url
        try:
            ui_page = __open_ui_tab(instance, ctx, "running", front=True, back_to=page)
        except Exception as e:
            ui_page = None
            instance.log_message(
                f"# Tab UI gagal dibuka ({str(e)[:80]}), lanjut tanpa UI", "red_tag"
            )

        if cekapprov == True:
            msgapprov = " and approving"
        elif cekapprov == "Reject":
            msgapprov = " and rejecting"
        else:
            msgapprov = ""

        if is_single and target_rows:
            start_idx = target_rows[0]
            row_indices = range(start_idx, lendf)
        else:
            row_indices = [i for i in target_rows if i < lendf]

        instance.log_message(
            f"# Loading for {len(row_indices)} data, length dataframe: {lendf}. Mulai data{msgapprov}..."
        )

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            if not cekapprov and not func:
                raise ValueError(
                    "Robot bingung mau ngapain, gada approv, gada getdata juga"
                )
            futures = []
            for idx, i in enumerate(row_indices):
                if dflist[i]["status_work"] in [True, "True"]:
                    instance.log_message(
                        f"[tab:0] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Approv'd, skip"
                    )
                    continue
                elif dflist[i]["id"] in [None, "", "skip", "SKIP", "-"]:
                    instance.log_message(
                        f"[tab:0] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | No ID, skip"
                    )
                    continue
                worker_id = (idx % MAX_WORKERS) + 1
                try:
                    f = executor.submit(
                        __row_mainfunc,
                        i,
                        instance,
                        lendf,
                        dflist,
                        idlog,
                        filename,
                        func,
                        api_headers,
                        cekapprov,
                        worker_id,
                        CHROME_PORT,
                    )
                    futures.append(f)
                except Exception as e_submit:
                    instance.log_message(
                        f"Gagal memasukkan index-{i} ke Thread Pool: {e_submit}",
                        "red_tag",
                    )
            instance.log_message(
                f"# {len(futures)} work mengantre ({MAX_WORKERS} tab)..."
            )

            __row_parent_worker(
                instance, futures, page, api_headers, reauth_url=target_url
            )
            total_gagal = 0
            for i in row_indices:
                status = dflist[i].get("status_work")
                if status not in [True, "True"]:
                    total_gagal += 1

            instance.log_message(f"=== RINGKASAN EKSEKUSI ===")
            if total_gagal > 0:
                instance.log_message(
                    f"Total Gagal: {total_gagal} baris kerja.", tag="red_tag"
                )
            else:
                instance.log_message(f"Semua baris sukses diproses!", tag="green_tag")
        instance.log_message(
            f"# DONEEE file {filename} updated ---------------------------------"
        )
    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(
            f"# Terjadi error on line: {str(exc_tb.tb_lineno)} ({str(e).split('Stacktrace:')[0]})",
            "red_tag",
        )
        instance.log_message(f"Error di thread data __mainfunc: {e}", tag="red_tag")
    finally:
        if p_instance is not None:
            __cleanup_worker(instance, ui_page, p_instance, remove_tmpfile=True, ctx=ctx)
        instance.isdone = 1


# =====================================================================
# FUNC PENUNJANG CORE
# =====================================================================


def __get_playwright_page(cdp_url=CHROME_PORT):
    """
    Fungsi helper untuk connect ke browser Chrome yang sudah terbuka.
    Bisa dipanggil di thread mana saja.
    """
    p_instance = None
    try:
        p_instance = sync_playwright().start()
        browser = p_instance.chromium.connect_over_cdp(cdp_url, timeout=10000)
        context = browser.contexts[0]
        page = __pick_work_page(context)  # jangan ambil tab UI index.html
        return p_instance, context, page
    except Exception as e:
        if p_instance:
            p_instance.stop()
        raise RuntimeError(f"Gagal connect ke browser: {e}")


def __check_stop(instance):
    """Check if stop button is pressed"""
    if instance.stop_event.is_set():
        raise InterruptedError("Process stopped by user.")

def __pick_work_page(ctx, ui_url=""):
    """Pilih tab kerja (bukan tab UI index.html); buat baru jika belum ada."""
    for pg in ctx.pages:
        try:
            u = pg.url or ""
            if not u.startswith("file://") and "index.html" not in u.lower():
                return pg
        except Exception:
            continue
    return ctx.new_page()


def __gotolink(instance, link, username="", password=""):
    """Navigasi ke link target di tab kerja (bukan tab UI).
    Jika URL mengarah ke SSO BPS, jalankan login SSO terlebih dahulu.
    """
    p_instance = None
    try:
        p_instance, ctx, _ = __get_playwright_page()
        __check_stop(instance)

        target_url = (link or "").strip()
        if not target_url.startswith(("http://", "https://")):
            target_url = "https://" + target_url

        ui_url = __ui_url(instance) or ""
        work_page = __pick_work_page(ctx, ui_url=ui_url)

        if "bps.go.id" in target_url and ("sso" in target_url or "accounts" in target_url):
            __loginsso(instance, target_url)
        else:
            work_page.goto(target_url, wait_until="domcontentloaded", timeout=30000)

        # Buka/jaga tab UI terpisah di belakang tab kerja
        try:
            __open_ui_tab(instance, ctx, "ready", front=False, back_to=work_page)
        except Exception:
            pass

        title = work_page.title()
        instance.log_message(
            f"Sukses: link target terbuka. Title Page: {title}", "green_tag"
        )
        return work_page
    except Exception as e:
        instance.log_message(f"Error di __gotolink: {e}", "red_tag")
        return None
    finally:
        if p_instance is not None:
            try:
                p_instance.stop()
            except Exception:
                pass

def __loginsso(instance, link):
    """Login sso auto on main app"""
    instance.log_message("Mencoba login SSO, pastikan udah VPN...")
    try:
        # 1. Coba hubungkan ke browser yang sudah ada
        p_instance, ctx, page = __get_playwright_page()  # konek ke playwr
        if instance.stop_event.is_set():
            instance.set_button_disabled(
                instance.btn_stop_app, disabled=True, active_bg=instance.BG_INPUT
            )
            raise InterruptedError("Process stopped by user.")

        page.goto("https://sso.bps.go.id")
        page.wait_for_load_state("domcontentloaded")
        # page.get_by_role("link", name="Login SSO BPS").click(timeout=20000)

        # cek apakah sudah login
        elemen_dashboard = page.locator("text=Sign Out")
        # username_field.wait_for(state="visible", timeout=10000)
        username_field = page.get_by_role("textbox", name="Username")
        if elemen_dashboard.is_visible():
            current_value = username_field.input_value()
            # if current_value.strip() != "":
            instance.log_message(
                f"Sudah login dengan username: {current_value}...", "green_tag"
            )
            # JANGAN isi username lagi, langsung eksekusi kode setelah login di sini
            pass
        else:
            # Jika kosong, baru lakukan klik dan ketik username baru
            # username_field = page.get_by_role("textbox", name="Username or email")
            username_field.click()
            username_field.fill(instance.username_entry.get())
            page.get_by_role("textbox", name="Password").click()
            page.get_by_role("textbox", name="Password").fill(
                instance.password_entry.get()
            )
            page.get_by_role("button", name="Log In").click()
            time.sleep(5)  # wait for redirect
            instance.log_message("Login SSO done")
        # instance.driver.get(link) #reopen the link after login
        page.goto(link)
        instance.log_message(f"Sukses: link target terbuka. Title Page: {page.title()}")
    except Exception as e:
        instance.log_message(f"Error di thread data loginsso: {e}", tag="red_tag")

def isdone(instance, page=None, output=None, navigate_ui=True, ctx=None):
    """Alternatif instance.isdone=1 karena bug"""
    instance._done_shown = True
    instance.change_status("STATUS: DONE! Running selesai", color="green")
    instance.set_button_disabled(
        instance.btn_stop_app, disabled=True, active_bg=instance.BG_INPUT
    )
    if page:
        # p_instance, ctx, page = __get_playwright_page()  # konek ke playwr
        try:
            page = __open_ui_tab(instance, ctx, "running", front=True, back_to=None)
            if navigate_ui:
                page.goto(__ui_url(instance) or instance.getassets("index.html"), wait_until="domcontentloaded", timeout=15000)
            page.evaluate("document.body.setAttribute('data-status', 'done')")
        except Exception:
            pass
    if output:
        instance.log_message(
            f"Running program berhasil diproses. Cek file output", tag="green_tag"
        )
    else:
        instance.log_message(f"Running program berhasil diproses.", tag="green_tag")


def __check_isdone(instance):
    """Pantau thread utama; tampilkan DONE sekali setelah thread benar-benar selesai."""
    job = getattr(instance, "_done_job", None)
    if job:
        instance.master.after_cancel(job)
    if instance.thread is not None and instance.thread.is_alive():
        instance._done_job = instance.master.after(1000, __check_isdone, instance)
        return
    instance._done_job = None
    if not getattr(instance, "_done_shown", False):
        isdone(instance, page=instance.page, output=True, ctx=instance.ctx)
    instance._done_shown = False
    instance.isdone = 1


def ver(instance, var=""):
    """Get a version app (exe, core, dan tiap plugin)"""
    if var != "":
        instance.isdone = 0
        instance.log_message(
            f"Exe: {getattr(instance, 'EXE_VERSION', '-')} | Core: {CORE_VERSION}"
        )
        for fname, info in PLUGINS.items():
            instance.log_message(f"  plugins/{fname}: {info.get('version', '-')}")
        instance.isdone = 1
    return APP_VERSION


def configvar(instance, var=""):
    """Get list of config variables"""
    if var == 1:
        instance.isdone = 0
        instance.log_message(f"Config variables: {list(globals().keys())}")
        instance.isdone = 1
        return var

    # JIKA 'var' ADALAH STRING (CONTOH: "NUM")
    if isinstance(var, str):
        # Mengambil nilai dari global variable, kembalikan None jika tidak ditemukan
        return globals().get(var, None)

    return var
