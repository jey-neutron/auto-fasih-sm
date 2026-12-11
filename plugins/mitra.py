# =====================================================================
# plugins/mitra.py  -- Manajemen mitra
# Taruh file ini di folder plugins/ (di samping exe). Fungsi publik (tanpa awalan _) otomatis muncul di dropdown.
# =====================================================================
PLUGIN_VERSION = 'v1.0.0'

import ast
import json
import time
import pandas as pd
from lzstring import LZString
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

# fungsi inti dari core.py
from core import (
    __check_stop,
    __get_playwright_page,
)

def mitra_geturl(instance=None,var='[]'):
    '''Generate url mitra dari var yg diinput. Var=["id_ms", "id_mitra", "kd_survei", "id_keg", "kd_prov"]'''

    allowed_keys = ["id_ms", "id_mitra", "kd_survei", 'id_keg', 'kd_prov']
    listvar = ast.literal_eval(var)
    a = dict(zip(allowed_keys, listvar))
    
    # Membuat format string yang di-concat seperti di JS
    concat_str = f"{a.get('id_ms')},{a.get('id_mitra')},{a['kd_survei']},{a['id_keg']},{a['kd_prov']}"
    
    # Ubah string tersebut menjadi format JSON string
    # JS: JSON.stringify(...)
    json_str = json.dumps(concat_str)
    
    # Kompresi menggunakan LZString ke format Encoded URI Component
    lz = LZString()
    compressed = lz.compressToEncodedURIComponent(json_str)
    
    return f"https://mitra.bps.go.id/c/{compressed}"

def mitra_kartu(instance,var):
    '''Generate kartu petugas dari data csv. Df.columns harus ada: nama, sobat_id, id_ms, id_mitra, kd_survei, id_keg, kd_prov'''
    instance.isdone = 0
    namafile = instance.filename_entry.get()
    df = pd.read_csv(namafile, sep=instance.pilsep.get()).astype('str')
    # cek col
    instance.log_message(f'Data loaded with columns: {df.columns}')
    target_cols = ['nama', 'sobat_id', 'id_ms', 'id_mitra', 'kd_survei', 'id_keg', 'kd_prov']
    missing_cols = list(set(target_cols) - set(df.columns))
    if missing_cols: 
        instance.log_message(f"Missing columns: {missing_cols}", "red_tag")
        raise ValueError('Error, column di csv tidak ditemukan')

    df['url'] = ''
    df['status'] = ''

    # make url from df sekalian generate kartu
    from plugins import addon as _addon  # import lazy: gen_mergemail ada di plugins/addon.py
    instance.log_message('Creating column url')
    for i in range(len(df)):
        try:
            df.loc[i, 'url'] = mitra_geturl(var=str([df.loc[i,"id_ms"], df.loc[i,"id_mitra"], df.loc[i,"kd_survei"], df.loc[i,"id_keg"], df.loc[i,"kd_prov"]]))
            config = {
                "bg_path": r"cocard-template.png",
                "text_box": (200, 955, 1000, 970), # start x, start y, width box, height box; sementara yg kepake baru y aja
                "qr_box": (450, 1148, 330, 330),
                "font_size": 80, 
                "font_type": r"Raleway-SemiBold.ttf"
            }
            output_name = str(df.loc[i,'nama']) + "_"+ str(df.loc[i,'sobat_id'])[:35]+ '.png'
            res= _addon.gen_mergemail(instance, var=None, nama=df.loc[i, 'nama'], data_qr=df.loc[i, 'url'], 
                            cfg=config, output_name=output_name)
            if not res : 
                df.loc[i, 'status'] = 'Gagal'
                raise ValueError('Program dihentikan')
            df.loc[i, 'status'] = 'Sukses'
            instance.log_message(f"Sukses Generate: {output_name}")

        except Exception as e:
            df.loc[i, 'url'] = str(e)
            df.loc[i, 'status'] = str(e)
            instance.log_message(f"Error on row-{i}: {e}", "red_tag")

            instance.isdone=1
            return

    df.to_csv(namafile, index=False, sep=instance.pilsep.get())
    instance.isdone = 1

def mitra_addpenawaran(instance, var):
    '''Manmit autobrowser add to penawaran survey dari mitra kepka, df.columns = nama, status (kosong). Pastikan browser sudah sampe ke menu milih dari kepka.'''
    log_message = instance.log_message
    p_instance, ctx, page = __get_playwright_page() #konek ke playwr
    
    namafile = instance.filename_entry.get()
    df = pd.read_csv(namafile, sep=instance.pilsep.get())
    if 'Nama' in df.columns:
        df = df.rename(columns={'Nama': 'nama'})

    log_message('csv read')
    gagal = 0
    j = 0
    
    for i in range(len(df)):
        __check_stop(instance)
        log_message(f"# {df.loc[i, 'nama']} otw")

        if df.loc[i, 'status'] == 'skip' or df.loc[i, 'status'] == 'done' or df.loc[i, 'status'] == 'kosong':
            log_message('already done')
            continue
        page.get_by_role("textbox", name="Cari").click()
        page.get_by_role("textbox", name="Cari").fill(df.loc[i, 'nama'])
        time.sleep(1)
        try:
            # el = page.locator("div:nth-child(2) > .col-12.col-md-6")
            el = page.locator("div").filter(has_text=df.loc[i, 'nama'][:17] ).first
            try:
                el.wait_for(timeout=1000, state="visible")
            # if el.count() > 0:
                stat = el.first.text_content() 
                if 'Sudah Terdaftar' in stat:
                    df.loc[i,'status'] = 'skip'
                    log_message('sudah daftar')
                    df.to_csv(namafile, index=False, sep=instance.pilsep.get())
                    continue
                page.locator(".fa.fa-plus.text-success").click()
                df.loc[i,'status'] = 'done'

                j += 1
                time.sleep(0.5)

            # else:
            except PlaywrightTimeoutError:
                df.loc[i,'status'] = 'kosong'
                log_message('kosong')
                df.to_csv(namafile, index=False, sep=instance.pilsep.get())
                continue
            
        except Exception as e:
            df.loc[i, 'status'] = 'error'
            log_message(e)
            gagal +=1
            if gagal > 3: break
            df.to_csv(namafile, index=False,sep=instance.pilsep.get())
            continue
            
        # page.locator(".fa.fa-plus.text-success").click()
        # page.get_by_role("link", name="Terpilih").click()
        # page.locator(".d-flex.justify-content-between.px-2").first.click()

        #i+= 1
        if j > 20: 
            time.sleep(1)
            page.get_by_role("tab", name="Terpilih").click()
            page.get_by_role("button", name="Tawarkan", exact=False).click()
            # page.locator("#ptMeowOn6p1AEvFE > .modal-dialog > .modal-content > .modal-header > .btn-close").select_option("54")
            page.locator("select.swal2-select").select_option(value="54")
            page.get_by_role("button", name="Ya, Saya Yakin!").click()
            page.get_by_role("button", name="Kosongkan", exact=False ).click()
            page.get_by_role("button", name="Ya", exact=True).click()
            time.sleep(2)
            page.get_by_role("tab", name="Cari").click()
            page.get_by_role("textbox", name="Cari").click()
            df.to_csv(namafile, index=False, sep=instance.pilsep.get())
            j=0
            # break
            continue


    log_message('SLESE')
