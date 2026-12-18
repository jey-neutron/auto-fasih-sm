# =====================================================================
# core.py  -- INTI Auto-Fasih-SM (browser, login SSO, request API, worker, dll)
# File ini di-load dari LUAR exe oleh pluginloader.py, jadi bisa di-patch tanpa compile ulang.
# Plugin (plugins/*.py) mengambil fungsi inti dari sini: `from core import __check_stop, ...`
# =====================================================================
import os

# =====================================================================
# KONFIGURASI USER (Silakan ubah jika lokasi Chrome berbeda)
# =====================================================================
USER_BROWSER_PATH = r"C:\chrome-win\chrome.exe" 

# =====================================================================
# KONFIGURASI SISTEM
# =====================================================================
CORE_VERSION = 'v3.0.2' 
APP_VERSION = CORE_VERSION  # alias, dipakai ver() & judul window
TIMEOUT_REQUEST = 60000 #ms
ROW_REQUEST = 50 #jml row yg diambil dari request getlistdata
MAX_WORKERS = 3 #jml tab/worker
MAX_RETRY = 30 #jml error trus retrying
CHROME_PORT = "http://localhost:9222"
BROWSER_TYPE = "chromium"

def __cari_browser_path(custom_path):
    # 1. Cek inputan user terlebih dahulu (jika diisi dan filenya ada)
    if custom_path and os.path.exists(custom_path):
        return custom_path

    # 2. Fallback: Cek lokasi instalasi default Chrome & Edge di Windows
    default_paths = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),      # Chrome 64-bit
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"), # Chrome 32-bit
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),      # Chrome User-level
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),# Edge 64-bit
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),     # Edge Alternatif
    ]
    
    for path in default_paths:
        if os.path.exists(path):
            return path

    # 3. Jika tetap tidak ketemu, kembalikan inputan awal agar error-nya jelas
    return custom_path

BROWSER_PATH = __cari_browser_path(USER_BROWSER_PATH)

# diisi otomatis oleh pluginloader.load_all() -> dipakai help() & ver()
PLUGINS = {}      # {'mitra.py': {'version': ..., 'funcs': {nama: docstring}}}
LOAD_ERRORS = []  # plugin yg gagal di-load

# konfig
import csv
import inspect
import json
import os
import random
import sys
import threading
import time
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from urllib.parse import unquote

# =====================================================================
# FUNC INTRODUCTION
# =====================================================================

def help(instance, var=''):
    '''Get list of functions, jalankan dengan pilihan 'NonApprov' '''
    # nama2 ini disembunyikan dari dropdown (dipakai main app lewat return value)
    exclude_fun_list = ["datetime", "sync_playwright", 'expect', 'unquote', 'PlaywrightTimeoutError',
                        'LZString', 'ThreadPoolExecutor', 'wait', 'isdone', 'configvar']
    try:
        if var == 1:
            instance.isdone = 0
            instance.log_message("List of available functions:")

            def tulis(judul, daftar):
                instance.log_area.insert("end", f"\n== {judul} ==\n", "red_tag")
                for nama, doc in daftar.items():
                    instance.log_area.insert("end", "[-]")
                    instance.log_area.insert("end", f" {nama}", "red_tag")
                    instance.log_area.insert("end", f" ({(doc or '').strip().lower()})\n")
                instance.log_area.see("end")

            # fungsi milik core.py sendiri (bukan hasil import)
            core_funcs = {n: o.__doc__ for n, o in globals().items()
                            if inspect.isfunction(o) and o.__module__ == __name__
                            and not n.startswith("_") and n not in exclude_fun_list}
            tulis(f"core.py {CORE_VERSION}", core_funcs)

            # fungsi dari tiap plugin
            for fname, info in PLUGINS.items():
                daftar = {n: d for n, d in info.get('funcs', {}).items() if not n.startswith("_")}
                tulis(f"plugins/{fname} {info.get('version', '')}", daftar)
            for err in LOAD_ERRORS:
                instance.log_area.insert("end", f"[!] gagal load: {err}\n", "red_tag")

            instance.log_area.insert("end", f"\n[-] NOTE Tambahan:")
            instance.log_area.insert("end", f"\n[-] Get List Data khusus buat fasih-sm aja")
            instance.log_area.insert("end", f"\n[-] Kosongin 'Fungsi Tambahan'/Pilih 'opsional' jika misal mau approval aja tanpa get data fasih-sm")
            instance.log_area.insert("end", f"\n[-] Anda bisa mengganti isian default username sso dengan mengisi file 'tempuser.txt' ")
            instance.log_area.insert("end", "\n")
            instance.isdone = 1
        return exclude_fun_list
    except Exception as e:
        instance.log_message(f'Error: {e}', 'red_tag')

def getrandomcat(instance, var=1):
    '''Who knows'''
    listres=["      /\\___/\\\n     ( - . - )  Zzz\n    /  \\___/  \\\n   (___________)",
            "     /\\_/\\\n   =( -.- )=  Zzz\n    (  \"  )__",
            "   /\\/\\  \n  ( u.u) Zzz\n  (_)(_)__",
            "   /\\_/\\\n  (=-.-=)  zzZ\n  (\")(\")__",
            "  |\\_/,|   \n  | u.u|  zzZ\n  (  w  )  ",
            "    /\\_/\\\n  =( u.u )=  Zzz\n  __(__)",
            "   /\\___/\\\n  ( - . - ) zZz\n  [=======]"]
    if var !=1:
        try:
            var = int(var)
            if var>=len(listres):
                instance.log_message(f'Melebihi max list ({len(listres)})', 'red_tag')
                var=random.randint(0,len(listres)-1)
        except Exception as e:
            instance.log_message(f'Err: {e}', 'red_tag')
            var=random.randint(0,len(listres)-1)
        instance.log_message(f'Selected: {var}')
        res = listres[var]
    else : res= random.choice(listres)
    instance.log_area.insert("end", f"\n{res}\n")
    instance.log_area.see("end")
    __check_stop(instance)

def render(instance,var):
    """Memanggil index.html dengan pilihan variable terlampir, var='done', 'running', 'ready' """
    p_instance, ctx, page = __get_playwright_page() #konek ke playwr
    instance.log_message(f'Rendering HTML. Var="done", "running", "ready". Chosen: {var} ')
    page.goto(instance.getassets('index.html'))
    if var != 1:
        page.evaluate(f"document.body.setAttribute('data-status', '{var}')")
    instance.log_message('Selesai')
    __check_stop(instance)

# Function to get list data
def __get_list_data (instance, namadf,  mode="w", sep=',', maxrow=0):
    '''Get dataframe dari prelist link fasih untuk dijadikan bahan, kemudian export ke csv juga. '''
    instance.isdone=0
    try:
        p_instance, ctx, page = __get_playwright_page() #konek ke playwr
        target_url = "https://fasih-sm.bps.go.id/app/api/analytic/api/v2/assignment/datatable-all-user-survey-periode"
        # get req payload from reloading page
        instance.log_message('# Silakan klik tombol refresh table di atas table kanan (bukan refresh page)', 'red_tag')
        captured_req, api_url, api_payload, api_headers = __get_headers(page, target_url=target_url, reload=False)
        # instance.var1 = api_headers #sementara hasil get header dipakein di var1
        
        # mod req
        api_payload['length'] = ROW_REQUEST 
        api_payload['start'] = 0 # 50 100 150 dst
        # get response first load
        resp = __run_api_request(instance, ctx, "post", api_url, target_id=None, payload=api_payload, headers=api_headers)
        if resp is None:
            raise ValueError("API tidak mengembalikan data (Response is None)")
        if 'success' in resp and resp['success'] in [False, "false"]:
            raise ValueError(resp['message'])
        # resp = json.loads(response_json)
        total_hit = resp.get('totalHit', 0)
        instance.log_message(f"# Total data terdeteksi: {total_hit}")

        # gatekeeper
        if total_hit > 1000: 
            instance.log_message(f"ERROR: Total data ({total_hit}) melebihi batas 1000!", "red_tag")
            raise ValueError("Silakan perkecil kriteria wilayah filter Anda di Fasih terlebih dahulu.")
        
        # lolos <=1000
        master_data_list = []
        data_awal = resp.get('searchData', []) 
        master_data_list.extend(data_awal)
        instance.log_message(f"# Get {ROW_REQUEST} batch data pertama")

        # LOOP PENCICILAN (Mulai dari start=50, karena start=0 sudah diambil di atas)
        start_point = ROW_REQUEST
        while start_point < total_hit:
            __check_stop(instance)
            page.goto(instance.getassets('index.html'))
            page.evaluate("document.body.setAttribute('data-status', 'running')")

            instance.log_message(f"# Get data next batch, start from: {start_point+1}...")
            api_payload['start'] = start_point
            
            # Jeda tipis-tipis (politeness policy) agar server tidak mendeteksi serangan
            time.sleep(random.uniform(1.5, 5.0))
            
            # Tembak API untuk batch sekarang
            resp_next = __run_api_request(instance, ctx, "post", api_url, target_id=None, payload=api_payload, headers=api_headers)
            if resp_next is None:
                raise ValueError("API tidak mengembalikan data (Response is None)")
            if 'success' in resp_next and resp_next['success'] in [False, "false"]:
                raise ValueError(resp_next['message'])
            # resp_next = json.loads(response_json_next)
            
            data_batch = resp_next.get('searchData', [])
            if not data_batch:
                instance.log_message('- Data (sudah) kosong, break')
                break # Jika di tengah jalan data kosong, hentikan loop
                
            master_data_list.extend(data_batch)
            instance.log_message(f"- Berhasil ambil {len(data_batch)} data. Total: {len(master_data_list)}")
            
            # Naikkan kelipatan start (0 -> 50 -> 100 -> 150 dst)
            start_point += ROW_REQUEST
        
        if master_data_list:
            df = pd.DataFrame(master_data_list)
            listcol = ['id', 'surveyPeriodId', 'codeIdentity', 'assignmentStatusId', 'assignmentStatusAlias', 'data1', 'data2', 'data3', 'data4', 'data5', 'data6', 'data7', 'data8', 'data9', 'data10', 'dateCreated', 'isActive', 'currentUserUsername','lockedByUser', 'lockedByAnother']
            df = df[[c for c in listcol if c in df.columns]]
            df['link'] = 'https://fasih-sm.bps.go.id/app/assignment/'+ df['surveyPeriodId'].astype(str) + "/" + df['id'].astype(str)

            # save as csv
            if mode=="w":
                df.to_csv(namadf, index=False, sep=sep, mode="w")
            elif mode=="a":
                df.to_csv(namadf, index=False, sep=sep, mode="a", header=False)

            # get csv jml row
            with open (namadf,'r') as file:
                reader = csv.reader(file)
                jml_brs = len(list(reader)) - 1 #minus header
            instance.log_message(f"Done. List saved to '{namadf}'. Total baris: {jml_brs}","green_tag")
            
            # return df
        else:
            instance.log_message("Tidak ada data yang berhasil dikumpulkan.", "red_tag")
            return None

        # with open("resp.json", "w", encoding="utf-8") as f:
        #     json.dump(response_json, f, indent=4, ensure_ascii=False)
        # instance.log_message('exportedddddddddddddddddd')

    except Exception as e:
        import sys
        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(f"# Terjadi error di thread getlistdata on line: {str(exc_tb.tb_lineno)} {str(e).split('Stacktrace:')[0]} ", "red_tag")
    finally:
        time.sleep(1)
        isdone(instance, page=page, output=True)
        # Selalu tutup p_instance di blok 'finally' agar tidak hang
        try:
            p_instance.stop()
            instance.log_message("Koneksi Playwright di thread ditutup.")
        except NameError:
            # Terjadi jika get playwright page() gagal total di awal
            pass

# Function penunjang approv (and get data)
def __run_api_request(instance, context, method, target_url, target_id, msg="", payload=None, filename="data_survey.json", headers="", prefix_log=''):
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
            if cookie['name'] == 'XSRF-TOKEN': 
                csrf_token = unquote(cookie['value'])
                break
        
        # 2. SELEKSI HEADERS BERDASARKAN METHOD
        if headers == "":
            headers = {
                "X-XSRF-TOKEN": csrf_token,
                "Referer": "https://bps.go.id"
            }
            if method == "POST":
                headers["Content-Type"] = "application/json"

        log_message(f"{prefix_log}- Try {msg} request...")

        # 3. EKSEKUSI REQUEST (GET vs POST)
        if method == "POST":
            # Jika payload tidak diisi manual, buat payload default approval
            if not payload:
                status_approv = 'false' if 'revoke' in target_url else 'true' 
                payload = {
                    "assignmentId": target_id,
                    "statusApproval": status_approv,
                    "comment": "\"\""
                }
            response = context.request.post(target_url, headers=headers, data=payload, timeout=TIMEOUT_REQUEST)
        elif method == 'PUT':
            # Jika payload tidak diisi manual, buat dictionary datanya
            if not payload:
                payload = {
                    "id": target_id,
                    "jenis": "3",
                    "kegiatan": "lorem ipsum"
                }
            # Menggunakan params=payload agar otomatis diubah menjadi "id=123&jenis=3&kegiatan=lorem%20ipsum"
            response = context.request.put(target_url, headers=headers, params=payload, timeout=TIMEOUT_REQUEST)
        elif method == "GET":
            # Jika target_id dimasukkan sebagai Query Parameter (?assignmentId=123)
            if not payload:
                payload = {"assignmentId": target_id}
            response = context.request.get(target_url, headers=headers, params=payload,timeout=TIMEOUT_REQUEST) # ====== gaperlukah payload di GET? next
        elif method == "GET2":
            # Jika ID dimasukkan langsung di dalam URL path (misal: /api/data/123)
            url_with_id = f"{target_url}/{target_id}"
            response = context.request.get(url_with_id, headers=headers,timeout=TIMEOUT_REQUEST)
        
        else:
            log_message(f"{prefix_log}- Method {method} tidak didukung.")
            return None

        # 4. HANDLE RESPONSE (Dipakai bersama)
        if response.ok:
            raw_text = response.text()
            
            # Cek jika server membalas body kosong
            if not raw_text or not raw_text.strip():
                log_message(f"{prefix_log}- Warning: {method} status {response.status} tapi body kosong!", 'red_tag')
                return None

            try:
                response_json = json.loads(raw_text)
            except json.JSONDecodeError:
                # Cetak 200 karakter pertama untuk melihat isi asli dari server (misal HTML login)
                preview = raw_text[:200].replace('\n', ' ')
                log_message(f"{prefix_log}- Gagal parse JSON! Isi asli: {preview}", 'red_tag')
                return None

            log_message(f"{prefix_log}- {msg} success!")
            
            # Jika GET, simpan ke file JSON
            if method == "GET":
                with open(filename, "w", encoding="utf-8") as f:
                    json.dump(response_json, f, indent=4, ensure_ascii=False)
                
            return response_json
        else:
            log_message(f"{prefix_log}- {method} Gagal! Status: {response.status} - {response.text()}")
            return None


    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()

        log_message(f"{prefix_log}- Error pada {method} request on line {str(exc_tb.tb_lineno)}: {str(e).split('Call log:')[0]}")
        return None

# Function penunjang get header utk diinject
def __get_headers(page, target_url, reload=True):
    '''Get Header with reload, target_url adalah url expected after page reload. Jika ga reload, target_url adalah url yg diexpect ketika user trigger sesuatu dalam rentang 1 menit/TIMEOUT_REQ'''
    # get header from reloading page
    # with page.expect_request(target_url) as req_info:
        # page.reload()
    # captured_req = req_info.value
    ## modded captured_req
    captured_req = []
    if reload:
        def request_handler (request):
            if target_url in request.url:
                captured_req.append(request)
        page.on('request',request_handler)
        page.reload()
        page.wait_for_load_state('networkidle') #get semua req dlu
        page.remove_listener('request',request_handler) #remove listener save memori
    else:
        with page.expect_request(
                lambda request: target_url in request.url, timeout=TIMEOUT_REQUEST
            ) as req_info:
                # Blok ini sengaja dikosongkan karena kita menunggu aksi manual dari user di browser
                pass
        captured_req.append(req_info.value)

    if not captured_req:
        raise ValueError('No Match Request sent')
    captured_req = captured_req[-1]
    ##
    api_url = captured_req.url
    #### moded headers
    # moded payload
    api_payload = None
    if captured_req.post_data:
        try:
            api_payload = json.loads(captured_req.post_data)
        except json.JSONDecodeError:
            # Jika bukan JSON (misal form submission biasa), ambil text mentahnya
            api_payload = captured_req.post_data
    # moded headers
    api_headers = dict(captured_req.headers)  # Dibuat dict agar bisa di-pop
    pseudo_headers = [":authority", ":method", ":path", ":scheme", "content-length"]
    for key in pseudo_headers:
        api_headers.pop(key, None)
    # moded csrf token refreshing
    csrf_token = ""
    for cookie in page.context.cookies():
        if cookie['name'] == 'XSRF-TOKEN': 
            csrf_token = unquote(cookie['value'])
            break
    if csrf_token:
        api_headers["X-XSRF-TOKEN"] = csrf_token
    ### end moded headers
    return captured_req, api_url, api_payload, api_headers

# read csv penunjang mainfunc
def __read_csv_dflist(instance, filename, sep, kolwjb, err_msg, sheet_if_xlsx=None):
    '''Baca csv jadi dflist + cek kolom wajib. Return (df, dflist, lendf), atau (None,None,None) kalau gagal'''
    try:
        if sheet_if_xlsx is not None:
            df = pd.read_excel(filename, sheet_name=sheet_if_xlsx)
        else:
            df = pd.read_csv(filename, sep=sep)
        df = df.astype(str)
        if 'status_work' not in df.columns:
            df['status_work'] = ""
        if not kolwjb.issubset(df.columns):
            raise ValueError(err_msg)
        lendf = len(df)
        dflist = df.to_dict(orient='records')
        return df, dflist, lendf
    except Exception as e:
        instance.log_message(f'ERROR: {e}', tag="red_tag")
        instance.isdone = 1
        return None, None, None

# finally cleanup penunjang mainfunc
def __cleanup_worker(instance, page, p_instance, remove_tmpfile=False):
    '''Cleanup akhir: hapus temp file (opsional), isdone, tutup playwright'''
    if remove_tmpfile:
        try:
            instance.log_message('Removing temporary file')
            os.remove('data_survey.json')
        except Exception:
            instance.log_message("Ups, File emang gada")
    isdone(instance, page=page, output=True)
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
worker_resume_on_none = threading.Event()
worker_resume_on_none.set() # True berarti jalan, False berarti pause, butuh refresh
worker_resume_on_jeda = threading.Event()
worker_resume_on_jeda.set() # True berarti jalan, False berarti pause, jeda berkala
global_hitapi_counter = 0
global_hitretry = 0

# Function penunjang process per row
def __row_mainfunc(i, instance, lendf, dflist, idlog, filename, func, api_headers, cekapprov, idwork, cdp_url, 
                    single=False,method='get', target_url=None, payload=None):
    # Buat context dan tab baru khusus untuk thread ini agar tidak bentrok
    # instance.log_message(f"[tab:{idwork}] # {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | loading")
    
    __check_stop(instance)
    log_msg_list = []
    # Fungsi pembantu lokal agar kode di bawah tetap bersih
    def log_local(message, tag=None):
        log_msg_list.append((message, tag))
    class LogWrapper:
        def log_message(self, msg, tag=None): log_local(msg, tag)
    local_logger = LogWrapper()

    # Fungsi jeda
    def check_hitapi_rate_and_pause():
        global global_hitapi_counter
        # 1. Cek / Tunggu jika page utama sedang refresh until resume event di set kembali
        worker_resume_on_none.wait()
        worker_resume_on_jeda.wait()
        
        # 2. Hitung kelipatan 10 global
        with hitapi_counter_lock:
            global_hitapi_counter += 1
            current_count = global_hitapi_counter
            
        if current_count % 100 == 0 and current_count != 0:
            worker_resume_on_jeda.clear()
            instance.log_message(f'Udah hit: {current_count}, rehat dulu 30s-60s...','green_tag')
            instance.log_message(f'Bisa clear log biar ga berat...', 'green_tag')
            getrandomcat(instance)
            # time.sleep(60)
            for _ in range(60):
                time.sleep(1)
            worker_resume_on_jeda.set() #resume, end jeda

        elif current_count % (10*MAX_WORKERS) == 0 and current_count != 0:
            worker_resume_on_jeda.clear()
            instance.log_message(f'Udah hit: {current_count}, rehat dulu 30s-60s...','green_tag')
            instance.log_message(f'Bisa clear log biar ga berat...', 'green_tag')
            getrandomcat(instance)
            # time.sleep(30)
            for _ in range(30):
                time.sleep(1)
            worker_resume_on_jeda.set() #resume, end jeda

    with sync_playwright() as p_instance:
        ctx = None
        try:
            __check_stop(instance)
            # 0. CEK DAH APPROVED LOM ke1 -> pindah ke main thread, disini pengaman aja
            if dflist[i]['status_work'] in [True, "True"]:
                log_local(f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Approv'd, skip")
                err_msg=None
                return
            # perlukah cek approv yg ke2? ======

            # 1. CONNECT CONTEXT
            with tab_lock:
                # p_instance = sync_playwright().start()
                browser = p_instance.chromium.connect_over_cdp(cdp_url)
                ctx = browser.contexts[0]#()
                # page = browser.contexts[0].new_page()
                time.sleep(0.2)  # Jeda mikro agar websocket browser stabil
        
            __check_stop(instance)
            # 2. FUNCTION TAMBAHAN HERE
            target_id = dflist[i]['id']
            if func:
                try:
                    base_url = "https://fasih-sm.bps.go.id/app/api/assignment-general/api/assignment/get-by-assignment-id"
                    response = __run_api_request(local_logger, ctx, method=method, target_url=base_url, target_id=target_id, msg=f"GetData-row-{i}", headers=api_headers, prefix_log=f'[tab:{idwork}] ')
                    
                    if response is None:
                        worker_resume_on_none.clear() # Perintahkan main thread untuk pause & refresh
                        worker_resume_on_none.wait()  # Worker ini ikut tertidur menunggu refresh selesai
                        raise ValueError("API tidak mengembalikan data (Response is None)")
                    if 'success' in response and response['success'] in [False, "false"]:
                        raise ValueError(response['message'])
                    
                    # ketika apireq get nya success, maka kesini, jika ga, skip. 
                    # get a dict value per row from web (init dict from func)
                    resultDict = func()

                    for key, value in resultDict.items():
                        if "err" in key.lower():
                            log_local(f"Ada error dengan value: {value}")
                            raise ValueError(f"Ada error dengan value: {value}")
                    
                    # Update data 
                    dflist[i].update(resultDict)
                    time.sleep(random.uniform(1, 2)) #kasih jeda
                    
                except ValueError as e: #err on resultDict 
                    exc_type, exc_obj, exc_tb = sys.exc_info()
                    err_msg = str(e).split("Stacktrace:")[0]
                    log_local(f"# Terjadi error on GetData [tab:{idwork}] on id: {target_id} ({err_msg})", 'red_tag')
                    log_local(err_msg, "red_tag")
                    
                    return

            # 3. PROSES APPROVE / REJECT
            if cekapprov != False:
                try:
                    if cekapprov == True:
                        payload = {
                            "assignmentId": target_id,
                            "statusApproval": 'true',
                            "comment": "\"\""
                        }
                        msg = f"Approving-row-{i}"

                    elif cekapprov == "Reject":
                        target_url = f"https://fasih-sm.bps.go.id/app/api/assignment-approval/api/v2/get-button-approval?assignmentId={target_id}"
                        response = __run_api_request(local_logger, ctx, method="post", target_url=target_url, target_id=target_id, msg=f"Cek-status-row-{i}", payload={}, headers=api_headers, prefix_log=f'[tab:{idwork}] ') 
                        time.sleep(1)
                        
                        if response['data'] >= 2: # Sudah diapprove pengawas
                            target_url = "https://fasih-sm.bps.go.id/app/api/assignment-approval/api/v2/revoke-approval" # Revoke
                            response = __run_api_request(local_logger, ctx, method="post", target_url=target_url, target_id=target_id, msg=f"Revoking-row-{i}", headers=api_headers, prefix_log=f'[tab:{idwork}] ') 
                            time.sleep(1)
                        elif response['data'] == 1: 
                            pass
                        else: 
                            raise ValueError(f"{response['message']} - Error code {response['errorCode']}")

                        payload = {
                            "assignmentId": target_id,
                            "statusApproval": "false",
                            "comment": "\"\""
                        }
                        msg = f"Rejecting-row-{i}"
                    
                    # reject or approv
                    target_url = "https://fasih-sm.bps.go.id/app/api/assignment-approval/api/v2/approval"
                    response = __run_api_request(local_logger, ctx, method="post", target_url=target_url, target_id=target_id, msg=msg, payload=payload, headers=api_headers, prefix_log=f'[tab:{idwork}] ') 

                    if response is None:
                        worker_resume_on_none.clear() # Perintahkan main thread untuk pause & refresh
                        worker_resume_on_none.wait()  # Worker ini ikut tertidur menunggu refresh selesai
                        raise ValueError("API tidak mengembalikan data (Response is None)")
                            
                    if 'success' in response and response['success'] in [False, "false"]:
                        raise ValueError(response['message'])

                    time.sleep(random.uniform(1, 2)) #jeda

                except Exception as e:
                    err_msg = str(e).split("Stacktrace:")[0]
                    log_local(f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Skip gabisa approv")
                    log_local(f"Error approv {e}", "red_tag")
                    
                    return

            # 4. JIKA GADA APA APA
            if not cekapprov and not func and not single: # artine ga approv ga get data juga
                log_local('NGAPAIN BRUH?', 'red_tag')
                return
                # log_local(f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | bisa approv si") # buat coba2 tadi
                # check_hitapi_rate_and_pause()
                # time.sleep(2)
            elif single:
                try:
                    response = __run_api_request(local_logger, ctx, method=method, target_url=target_url, 
                                                target_id=target_id, msg=f"Do-row-{i}", headers=api_headers, 
                                                payload=payload, prefix_log=f'[tab:{idwork}] ')
                    
                    if response is None:
                        worker_resume_on_none.clear() # Perintahkan main thread untuk pause & refresh
                        worker_resume_on_none.wait()  # Worker ini ikut tertidur menunggu refresh selesai
                        raise ValueError("API tidak mengembalikan data (Response is None)")
                    if 'success' in response and response['success'] in [False, "false"]:
                        raise ValueError(response['message'])
                    
                    # ketika apireq get nya success, maka kesini tpi sementara single dikosongin
                    time.sleep(random.uniform(1, 3)) #kasih jeda
                    check_hitapi_rate_and_pause()
                    
                except ValueError as e: #err on resultDict 
                    exc_type, exc_obj, exc_tb = sys.exc_info()
                    err_msg = str(e).split("Stacktrace:")[0]
                    log_local(f"# Terjadi error on GetData [tab:{idwork}] on id: {target_id} ({err_msg})", 'red_tag')
                    log_local(err_msg, "red_tag")
                    return
            else: # artine ada hit api req
                # PANGGIL fungsi hitung & jeda sebelum request API
                check_hitapi_rate_and_pause()

            # 5. END RESULT IF SUCCESS
            err_msg = None

        except Exception as e:
            # if 'Server Not Found' in page.title(): 
            #     log_local(f"# Error server not found, CEK VPN -------------------------------------------\n", "red_tag")
            #     return
            # page.goto(dflist[i]['link'])
            # try relogin sso ====== need update
            exc_type, exc_obj, exc_tb = sys.exc_info()
            log_local(f"# Terjadi error process row on line: {str(exc_tb.tb_lineno)} ({str(e).split('Stacktrace:')[0]})", 'red_tag')
            log_local(str(e).split("Stacktrace:")[0]+"\n", "red_tag")
                
        finally:
            with log_lock:
                log_local(f"[tab:{idwork}] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Done")
                # log to main app
                for msg, tag in log_msg_list: instance.log_message(msg, tag)
            # end and save to csv
            dflist[i]['status_work'] = err_msg if err_msg else True
            with csv_lock:
                dfbaru = pd.DataFrame(dflist)
                dfbaru.to_csv(filename, index=False, sep=instance.pilsep.get())
            time.sleep(0.2)

# row parent dari row_mainfunc
def __row_parent_worker(instance, futures, page):
    '''Loop monitoring worker: submit sudah jalan, tunggu selesai/refresh/stop'''
    from concurrent.futures import wait, FIRST_COMPLETED
    global global_hitapi_counter
    curr_retry = 0
    while True:
        if instance.stop_event.is_set() or curr_retry >= MAX_RETRY:
            if curr_retry >= MAX_RETRY:
                instance.log_message(f'Sudah melebihi maksimal retry error ({MAX_RETRY})')
            instance.log_message("Menghentikan seluruh antrean worker...", "red_tag")
            for f in futures:
                f.cancel()
            break

        if not worker_resume_on_none.is_set():
            instance.log_message("Worker mendeteksi API None. Merefresh page utama...", "red_tag")
            try:
                page.go_back(timeout=10000)
                time.sleep(5)
                page.reload()
                time.sleep(1)
                page.get_by_role("link", name="Lanjutkan dengan SSO", exact=True).click()
                time.sleep(5)
                page.goto(instance.getassets('index.html'))
                page.evaluate("document.body.setAttribute('data-status', 'running')")
                time.sleep(2)
                curr_retry += 1
            except Exception as e:
                instance.log_message(f"Gagal refresh page utama: {e}", "red_tag")
            finally:
                instance.log_message("Refresh selesai. Melanjutkan worker...")
                worker_resume_on_none.set()

        time.sleep(random.uniform(0.5, 0.9))
        done, not_done = wait(futures, timeout=1.5, return_when=FIRST_COMPLETED)
        if len(not_done) == 0:
            global_hitapi_counter = 0
            break

# Function approv (and get data)
def __mainfunc(instance, filename, cekapprov, target_rows, is_single, func=None, sep=',', idlog='codeIdentity'):
    '''Get data dari Fasih dengan membuka linknya dari dataframe df, kemudian export ke csv. Kemudian akan approv juga jika tercentang sekalian approv'''
    instance.isdone = 0

    # 1. Baca csv dulu
    kolwjb = {idlog, 'id'}
    df, dflist, lendf = __read_csv_dflist(
        instance, filename, sep, kolwjb,
        f"Kolom '{idlog}' tidak ditemukan di csv, silakan update dulu"
    )
    if dflist is None:
        return

    try:
        # 2. Baru connect playwright
        p_instance, ctx, page = __get_playwright_page()
        # get req payload from reloading page
        target_url = "https://fasih-sm.bps.go.id/app/"#api/analytic/api/v2/assignment/datatable-all-user-survey-periode"
        instance.log_message('# Silakan klik tombol refresh table di atas table kanan (bukan refresh page)', 'red_tag')
        captured_req, api_url, api_payload, api_headers = __get_headers(page, target_url=target_url, reload=False)
        time.sleep(1)
                
        if page:
            page.goto(instance.getassets('index.html'))
            page.evaluate("document.body.setAttribute('data-status', 'running')")

        if cekapprov == True: msgapprov = ' and approving'
        elif cekapprov == "Reject": msgapprov = ' and rejecting'
        else: msgapprov = ""

        history_length = page.evaluate("window.history.length")
        if history_length > 1:
            try:
                page.go_back(timeout=5000)
            except Exception:
                pass

        # if instance.var1 == None: # sementara header disimpan di var1; gajadi, dipindah ke atas 
        #     # buat ambil header kan klo gada header yg kesimpen
        #     captured_req, api_url, api_payload, api_headers = __get_headers(page, page.url)
        # else :
        #     api_headers = instance.var1
        # time.sleep(1)

        page.goto(instance.getassets('index.html'))
        page.evaluate("document.body.setAttribute('data-status', 'running')")

        if is_single and target_rows:
            # Jika input cuma 1 angka (misal 5), ambil dari angka tersebut sampai lendf
            start_idx = target_rows[0]
            row_indices = range(start_idx, lendf)
        else:
            # Jika input berupa range/koma, hanya ambil index yang terdaftar dan valid
            row_indices = [i for i in target_rows if i < lendf]

        # instance.log_message(f"# Loading for {lendf-int(mulai)} data, length dataframe: {lendf}. Mulai data{msgapprov}...")
        instance.log_message(f"# Loading for {len(row_indices)} data, length dataframe: {lendf}. Mulai data{msgapprov}...")

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            if not cekapprov and not func:
                raise ValueError('Robot bingung mau ngapain, gada approv, gada getdata juga')
            futures = []
            for idx, i in enumerate(row_indices):
                if dflist[i]['status_work'] in [True, "True"]:
                    instance.log_message(f"[tab:0] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Approv'd, skip")
                    continue
                elif dflist[i]["id"] in [None, "", "skip", "SKIP", '-']:
                    instance.log_message(f"[tab:0] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | No ID, skip")
                    continue
                worker_id = (idx % MAX_WORKERS) + 1
                try:
                    f = executor.submit(
                        __row_mainfunc, i, instance, lendf, dflist, idlog, filename, func,
                        api_headers, cekapprov, worker_id, CHROME_PORT
                    )
                    futures.append(f)
                except Exception as e_submit:
                    instance.log_message(f"Gagal memasukkan index-{i} ke Thread Pool: {e_submit}", "red_tag")
            instance.log_message(f"# {len(futures)} work mengantre ({MAX_WORKERS} tab)...")

            __row_parent_worker(instance, futures, page)
            # 2. Hitung total gagal (yang status_work-nya bukan True atau "True")
            total_gagal = 0
            for i in row_indices:
                status = dflist[i].get('status_work')
                if status not in [True, "True"]:
                    total_gagal += 1

            # 3. Cetak log kesimpulan ringkas
            instance.log_message(f"=== RINGKASAN EKSEKUSI ===")
            if total_gagal > 0:
                instance.log_message(f"Total Gagal: {total_gagal} baris kerja.", tag="red_tag")
            else:
                instance.log_message(f"Semua baris sukses diproses!", tag="green_tag")
        instance.log_message(f"# DONEEE file {filename} updated ---------------------------------")
    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(f"# Terjadi error on line: {str(exc_tb.tb_lineno)} ({str(e).split('Stacktrace:')[0]})", 'red_tag')
        instance.log_message(f"Error di thread data __mainfunc: {e}", tag="red_tag")
    finally:
        __cleanup_worker(instance, page, p_instance, remove_tmpfile=True)

def __get_playwright_page(cdp_url=CHROME_PORT):
    """
    Fungsi helper untuk connect ke browser Chrome yang sudah terbuka.
    Bisa dipanggil di thread mana saja.
    """
    try:
        p_instance = sync_playwright().start()
        browser = p_instance.chromium.connect_over_cdp(cdp_url, timeout=10000)
        context = browser.contexts[0]
        # Ambil page pertama yang aktif
        page = browser.contexts[0].pages[0]
        return p_instance, context, page
    except PlaywrightTimeoutError as e:
        # Jika gagal, pastikan instance playwright ditutup agar tidak memory leak
        if p_instance: p_instance.stop()
        if browser and not browser.contexts:
            raise RuntimeError("Browser terhubung tapi tidak ada context/halaman aktif")
        raise RuntimeError(f"Gagal connect ke browser: {e}")

def __check_stop(instance):
    '''Check if stop button is pressed'''
    if instance.stop_event.is_set():
        raise InterruptedError("Process stopped by user.")

def __loginsso(instance, link):
    '''Login sso auto on main app'''
    instance.log_message("Mencoba login SSO, pastikan udah VPN...")
    try:
        # 1. Coba hubungkan ke browser yang sudah ada
        p_instance, ctx, page = __get_playwright_page() #konek ke playwr
        if instance.stop_event.is_set():
            instance.set_button_disabled(instance.btn_stop_app,disabled=True, active_bg=instance.BG_INPUT)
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
            instance.log_message(f"Sudah login dengan username: {current_value}...", "green_tag")
            # JANGAN isi username lagi, langsung eksekusi kode setelah login di sini
            pass
        else:
            # Jika kosong, baru lakukan klik dan ketik username baru
            # username_field = page.get_by_role("textbox", name="Username or email")
            username_field.click()
            username_field.fill(instance.username_entry.get())
            page.get_by_role("textbox", name="Password").click()
            page.get_by_role("textbox", name="Password").fill(instance.password_entry.get())
            page.get_by_role("button", name="Log In").click()
            time.sleep(5) #wait for redirect
            instance.log_message('Login SSO done')
        # instance.driver.get(link) #reopen the link after login
        page.goto(link)
        instance.log_message(f"Sukses: link target terbuka. Title Page: {page.title()}")
    except Exception as e:
        instance.log_message(f"Error di thread data loginsso: {e}", tag="red_tag")

def isdone(instance, page=None,output=None):
    '''Alternatif instance.isdone=1 karena bug'''
    instance.change_status("STATUS: DONE! Running selesai", color="green")
    instance.set_button_disabled(instance.btn_stop_app,disabled=True, active_bg=instance.BG_INPUT)
    if page:
        page.goto(instance.getassets('index.html'))
        page.evaluate("document.body.setAttribute('data-status', 'done')")
    if output:
        instance.log_message(f"Running program berhasil diproses. Cek file output", tag="green_tag")        
    else:
        instance.log_message(f"Running program berhasil diproses.", tag="green_tag")    


def ver(instance, var=''):
    '''Get a version app (exe, core, dan tiap plugin)'''
    if var==1:
        instance.isdone = 0
        instance.log_message(f"Exe: {getattr(instance, 'EXE_VERSION', '-')} | Core: {CORE_VERSION}")
        for fname, info in PLUGINS.items():
            instance.log_message(f"  plugins/{fname}: {info.get('version', '-')}")
        instance.isdone = 1
    return APP_VERSION

def configvar(instance, var=''): 
    '''Get list of config variables'''
    if var==1:
        instance.isdone = 0
        instance.log_message(f"Config variables: {list(globals().keys())}")
        instance.isdone = 1
        return var
    
    # JIKA 'var' ADALAH STRING (CONTOH: "NUM")
    if isinstance(var, str):
        # Mengambil nilai dari global variable, kembalikan None jika tidak ditemukan
        return globals().get(var, None)
        
    return var
