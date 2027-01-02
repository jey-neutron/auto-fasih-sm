# =====================================================================
# plugins/kiap.py  -- KIAP / Kipapp
# Taruh file ini di folder plugins/ (di samping exe). Fungsi publik (tanpa awalan _) otomatis muncul di dropdown.
# =====================================================================
PLUGIN_VERSION = 'v1.0.4'

import os
import sys
import time
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs


# fungsi inti dari core.py
from core import (
    __cleanup_worker,
    __get_headers,
    __get_playwright_page,
    __read_csv_dflist,
    __row_mainfunc,
    __row_parent_worker,
    __reset_worker_state,
    __run_api_request,
    __open_ui_tab,
    __sleep_jitter,
    isdone,
    CHROME_PORT,
)
# const
MAX_WORKERS = 2
PAUSE_EVERY = 15
PAUSE_TIME = 120  # 2 menit
test_delay = 5


def kiap_getrkid(instance,var):
    '''Get rkid dari Kipapp. Buka dulu page Rencana Kinerja yg ingin diambil rkid nya, masukkan url nya di Input Variabel Extra, abistu run ini'''
    instance.isdone=0
    p_instance = page = None
    try:
        # get var
        if var == 1 or 'kipapp.bps.go.id' not in str(var):
            raise ValueError('Invalid input. Input url page Rencana Kinerja yg ingin diambil rkid-nya!')
        # on this page, get matched url (mengandung rk) from reloading page
        p_instance, ctx, page = __get_playwright_page()
        target_url = "rk?skpid="
        # goto page rk
        # page.goto(var)
        page.goto('https://kipapp.bps.go.id/#/perencanaan-rencana-kinerja')
        instance.log_message('- Waiting, select Periode SKP yg ingin diambil rkid-nya','orange_tag')
        captured_req, api_url, api_payload, api_headers = __get_headers(page, target_url=target_url, reload=False)
        # get response 
        skpid = parse_qs(urlparse(api_url).query).get('skpid', ['-'])[0]
        instance.log_message(f'- Noted, gettin rkid dari url dan skpid={skpid}, url={api_url}', 'green_tag')
        # instance.log_message(f'- Noted, gettin rkid dari url dan skpid: {api_url}', 'green_tag')
        instance.log_message(f'- Copy tu SKPID-nya buat dimasukin di csv input kegiatan', 'orange_tag')
        resp = __run_api_request(instance, ctx, "get", api_url, target_id=None, payload=api_payload, headers=api_headers)
        if resp is None:
            raise ValueError("API tidak mengembalikan data (Response is None)")
        if 'success' in resp and resp['success'] in [False, "false"]:
            raise ValueError(resp['message'])
        
        # resp = json.loads(response_json)
        # total_hit = resp.get('totalHit', 0)
        # instance.log_message(f"# Total data terdeteksi: {total_hit}")
        result = []
        for rk in resp:
            result.append({
                'rkid' : rk['rkid'],
                'rencanakinerja' : rk['rencanakinerja'],
                'namatim' : rk['namatim'],
                'namaatasan' : rk['namaatasan']
            })
        # data[0] #rkid, rencanakinerja, namatim, namaatasan
        df_rkid = pd.DataFrame(result)
        
        # added template addkeg
        data_template = {
            'id':['1','2','3','4','5','6'],
            'skpid' : ['1405103','1405103','',"* dri 'skpid=' di url app Auto-Fasih",'* Yg bintang adalah kolom wajib. Format harus sama dengan contoh id 1 dan 2','* Isi seperti id 1 dan 2 di bawahnya. Hapus baris 1-6 ini jika sudah final'],    
            'rkid': ['155103','165103','','* dri sheet sebelah','',''],
            'kegiatan': ['Mengerjakan anomali','Submit','','*','',''],
            'tanggal': ['2025-01-02','2022-01-02','','* yyyy-mm-dd','',''],
            'tanggalselesai': ['2025-01-31','','','','',''],
            'progres': ['100','10','','* isi 0-100','',''],
            'jammulai': ['06:00','','','','',''],
            'jamselesai': ['23:59','','','','',''],
            'capaian': ['Anomali sudah selesai','Submit sudah 100%','','*','',''],
            'datadukung': ['http://url','http://url','','* format url','',''],
            'iscapaianskp': ['1','0','','* 1 jika masuk ke capaian skp','',''],
        }
        df_template = pd.DataFrame(data_template)

        # Ekspor ke excel
        nama_file_excel = 'TemplateKiap.xlsx'
        with pd.ExcelWriter(nama_file_excel, engine='openpyxl') as writer:
            # Sheet pertama dari data acak tadi
            df_rkid.to_excel(writer, sheet_name='getrkid', index=False)
            
            # Sheet tambahan kedua dari dataframe lain
            df_template.to_excel(writer, sheet_name='addkeg', index=False)
        # pd.DataFrame(result).to_csv('temp.csv', index=False, sep=instance.pilsep.get())
        instance.log_message(f'File saved to "{nama_file_excel}"', 'green_tag')

    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(f"# Terjadi error getrkid on: {str(exc_tb.tb_lineno)} ({str(e).split('Stacktrace:')[0]})", 'red_tag')
    finally:
        if p_instance is not None:
            __cleanup_worker(instance, page, p_instance, remove_tmpfile=True)

def kiap_addkeg(instance, var):
    '''Add pelaksanaan kinerja di Kipapp dari excel yg diberikan (data.csv diganti TemplateKiap.xslx kalo gada perubahan). Masukkan niplama di Input Variabel. Isian rkid dan skpid sementara diperoleh dari fungsi kiap_getrkid. \nKolom harus ada: id*(isi aja no urut), skpid*, rkid*, kegiatan*, tanggal*(yyy-mm-dd), tanggalselesai(yyy-mm-dd), progres*(0-100), jammulai, jamselesai, capaian*, datadukung*(url), iscapaianskp*(0/1). \nYg gada * boleh kosongin aja.'''
    filename = instance.filename_entry.get()
    URL = 'https://kipapp.bps.go.id/api/'

    # 1. Baca csv dulu
    kolwjb = {'skpid', 'rkid', 'kegiatan', 'tanggal', 'tanggalselesai',
            'progres', 'jammulai', 'jamselesai', 'capaian', 'datadukung', 'iscapaianskp'}
    df, dflist, lendf = __read_csv_dflist(
        instance, filename, instance.pilsep.get(), kolwjb,
        "Ada kolom yg tidak ditemukan di excel, silakan update dulu dan liat deskripsi. Nama kolom harus sama",
        sheet_if_xlsx='addkeg'
    )
    if dflist is None:
        return

    p_instance = page = ui_page = None
    idlog = 'kegiatan'
    try:
        row_indices = range(0, lendf)
        target_url = 'https://kipapp.bps.go.id/api/v1/kegiatan'

        # 2. Baru connect playwright
        p_instance, ctx, page = __get_playwright_page()
        if 'test' in str(var):
            ui_page = __open_ui_tab(instance, ctx, 'running', back_to=page)
            __sleep_jitter(
                                instance,
                                (test_delay * 0.8, test_delay * 1.2),
                                f"mode test ~{test_delay:g}s",
                            )
            isdone(instance, page=ui_page, output=True, navigate_ui=ui_page is not None, ctx=ctx)
            return
        elif '340' not in str(var):
            raise ValueError('NIP lama bener atau belum diinput?')
        
        page.goto('https://kipapp.bps.go.id/#/home')
        page.wait_for_load_state('networkidle') #get semua req dlu
        captured_req, api_url, api_payload, api_headers = __get_headers(
            page, f'https://kipapp.bps.go.id/api/v1/dashboard/rkpegawai?niplama={var}')
        time.sleep(1)

        # reset state worker + catat URL situs (tab Kipapp tetap di Kipapp, tidak pindah ke index.html)
        __reset_worker_state(page.url)
        # UI index.html di tab baru
        try:
            ui_page = __open_ui_tab(instance, ctx, 'running', back_to=page)
        except Exception as e_ui:
            ui_page = None
            instance.log_message(f"# Tab UI gagal dibuka ({str(e_ui)[:80]}), lanjut tanpa UI", "red_tag")

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = []
            submitted = 0

            for idx, i in enumerate(row_indices):
                if dflist[i]['status_work'] in [True, "True"]:
                    instance.log_message(f"[tab:0] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | Done, skip")
                    continue
                elif dflist[i]["rkid"] in [None, "", "skip", "SKIP", '-']:
                    instance.log_message(f"[tab:0] {i}/{lendf-1} | {str(dflist[i][idlog])[:20]} | No RKID, skip")
                    continue
                #keys = ["skpid", "rkid", "kegiatan", "tanggal", "tanggalselesai",
                #        "progres", "jammulai", "jamselesai", "capaian", "datadukung", "iscapaianskp"]
                keys = list(kolwjb)
                payload = {key: (None if pd.isna(dflist[i][key]) or dflist[i][key] == 'nan' else dflist[i][key]) for key in keys}
                worker_id = (idx % MAX_WORKERS) + 1
                try:
                    f = executor.submit(
                        __row_mainfunc, i, instance, lendf, dflist, idlog, filename, None,
                        api_headers, False, worker_id, CHROME_PORT,
                        True, 'post', target_url=target_url, payload=payload
                    )
                    futures.append(f)
                    submitted += 1
                except Exception as e_submit:
                    instance.log_message(f"Gagal memasukkan index-{i} ke Thread Pool: {e_submit}", "red_tag")
                    continue # <-- pastikan tidak ikut terhitung batch kalau gagal submit

                # <-- blok jeda per PAUSE_EVERY futures
                if PAUSE_EVERY > 0 and submitted % PAUSE_EVERY == 0:
                    instance.log_message(f"# Batch {submitted} work mengantre ({MAX_WORKERS} tab)...")
                    __row_parent_worker(instance, futures, page, api_headers, reauth_url=URL)
                    futures = []
                    __sleep_jitter(instance, (0.0, 5.0), reason=f"batch {submitted}", extra=PAUSE_TIME)

                    page.goto('https://kipapp.bps.go.id/#/home')
                    page.wait_for_load_state('networkidle') #get semua req dlu
                    captured_req, api_url, api_payload, api_headers = __get_headers(
                        page, f'https://kipapp.bps.go.id/api/v1/dashboard/rkpegawai?niplama={var}')

            # instance.log_message(f"# {len(futures)} work mengantre ({MAX_WORKERS} tab)...")
            # __row_parent_worker(instance, futures, page, api_headers, reauth_url='https://kipapp.bps.go.id/api/')
            # MOD here: sisa futures yang belum genap 20
            if futures:
                instance.log_message(f"# {len(futures)} work tersisa mengantre ({MAX_WORKERS} tab)...")
                __row_parent_worker(instance, futures, page, api_headers, reauth_url=URL)

        instance.log_message(f"# DONEEE isi file {filename} telah diupload ---------------------------------")
    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(f"# Terjadi error on line: {str(exc_tb.tb_lineno)} ({str(e).split('Stacktrace:')[0]})", 'red_tag')
        instance.log_message(f"Error di thread data kiap: {e}", tag="red_tag")
    finally:
        isdone(instance, page=ui_page, output=True, navigate_ui=ui_page is not None, ctx=ctx)
        instance.isdone=1
        if p_instance is not None:
            __cleanup_worker(instance, ui_page or page, p_instance, remove_tmpfile=False)
