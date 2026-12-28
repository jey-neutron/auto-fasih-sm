# =====================================================================
# plugins/mitra.py  -- Manajemen mitra
# Taruh file ini di folder plugins/ (di samping exe). Fungsi publik (tanpa awalan _) otomatis muncul di dropdown.
# =====================================================================
PLUGIN_VERSION = 'v1.0.2'

import ast
import json
import time
import pandas as pd
from lzstring import LZString
# from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from pathlib import Path
import re
import sys
from playwright.sync_api import Error as PlaywrightError, Page, TimeoutError as PlaywrightTimeoutError

# fungsi inti dari core.py
from core import (
    __check_stop,
    __get_playwright_page,
    __get_headers,
)

# def mitra_geturl(instance=None,var='[]'):
#     '''Generate url mitra dari var yg diinput. Var=["id_ms", "id_mitra", "kd_survei", "id_keg", "kd_prov"]'''

#     allowed_keys = ["id_ms", "id_mitra", "kd_survei", 'id_keg', 'kd_prov']
#     listvar = ast.literal_eval(var)
#     a = dict(zip(allowed_keys, listvar))
    
#     # Membuat format string yang di-concat seperti di JS
#     concat_str = f"{a.get('id_ms')},{a.get('id_mitra')},{a['kd_survei']},{a['id_keg']},{a['kd_prov']}"
    
#     # Ubah string tersebut menjadi format JSON string
#     # JS: JSON.stringify(...)
#     json_str = json.dumps(concat_str)
    
#     # Kompresi menggunakan LZString ke format Encoded URI Component
#     lz = LZString()
#     compressed = lz.compressToEncodedURIComponent(json_str)
    
#     return f"https://mitra.bps.go.id/c/{compressed}"

# def mitra_kartu(instance,var):
#     '''Generate kartu petugas dari data csv. Df.columns harus ada: nama, sobat_id, id_ms, id_mitra, kd_survei, id_keg, kd_prov'''
#     instance.isdone = 0
#     namafile = instance.filename_entry.get()
#     df = pd.read_csv(namafile, sep=instance.pilsep.get()).astype('str')
#     # cek col
#     instance.log_message(f'Data loaded with columns: {df.columns}')
#     target_cols = ['nama', 'sobat_id', 'id_ms', 'id_mitra', 'kd_survei', 'id_keg', 'kd_prov']
#     missing_cols = list(set(target_cols) - set(df.columns))
#     if missing_cols: 
#         instance.log_message(f"Missing columns: {missing_cols}", "red_tag")
#         raise ValueError('Error, column di csv tidak ditemukan')

#     df['url'] = ''
#     df['status'] = ''

#     # make url from df sekalian generate kartu
#     from plugins import addon as _addon  # import lazy: gen_mergemail ada di plugins/addon.py
#     instance.log_message('Creating column url')
#     for i in range(len(df)):
#         try:
#             df.loc[i, 'url'] = mitra_geturl(var=str([df.loc[i,"id_ms"], df.loc[i,"id_mitra"], df.loc[i,"kd_survei"], df.loc[i,"id_keg"], df.loc[i,"kd_prov"]]))
#             config = {
#                 "bg_path": r"cocard-template.png",
#                 "text_box": (200, 955, 1000, 970), # start x, start y, width box, height box; sementara yg kepake baru y aja
#                 "qr_box": (450, 1148, 330, 330),
#                 "font_size": 80, 
#                 "font_type": r"Raleway-SemiBold.ttf"
#             }
#             output_name = str(df.loc[i,'nama']) + "_"+ str(df.loc[i,'sobat_id'])[:35]+ '.png'
#             res= _addon.gen_mergemail(instance, var=None, nama=df.loc[i, 'nama'], data_qr=df.loc[i, 'url'], 
#                             cfg=config, output_name=output_name)
#             if not res : 
#                 df.loc[i, 'status'] = 'Gagal'
#                 raise ValueError('Program dihentikan')
#             df.loc[i, 'status'] = 'Sukses'
#             instance.log_message(f"Sukses Generate: {output_name}")

#         except Exception as e:
#             df.loc[i, 'url'] = str(e)
#             df.loc[i, 'status'] = str(e)
#             instance.log_message(f"Error on row-{i}: {e}", "red_tag")

#             instance.isdone=1
#             return

#     df.to_csv(namafile, index=False, sep=instance.pilsep.get())
#     instance.isdone = 1

# def mitra_addpenawaran(instance, var):
#     '''Manmit autobrowser add to penawaran survey dari mitra kepka, df.columns = nama, status (kosong). Pastikan browser sudah sampe ke menu milih dari kepka.'''
#     log_message = instance.log_message
#     p_instance, ctx, page = __get_playwright_page() #konek ke playwr
    
#     namafile = instance.filename_entry.get()
#     df = pd.read_csv(namafile, sep=instance.pilsep.get())
#     if 'Nama' in df.columns:
#         df = df.rename(columns={'Nama': 'nama'})

#     log_message('csv read')
#     gagal = 0
#     j = 0
    
#     for i in range(len(df)):
#         __check_stop(instance)
#         log_message(f"# {df.loc[i, 'nama']} otw")

#         if df.loc[i, 'status'] == 'skip' or df.loc[i, 'status'] == 'done' or df.loc[i, 'status'] == 'kosong':
#             log_message('already done')
#             continue
#         page.get_by_role("textbox", name="Cari").click()
#         page.get_by_role("textbox", name="Cari").fill(df.loc[i, 'nama'])
#         time.sleep(1)
#         try:
#             # el = page.locator("div:nth-child(2) > .col-12.col-md-6")
#             el = page.locator("div").filter(has_text=df.loc[i, 'nama'][:17] ).first
#             try:
#                 el.wait_for(timeout=1000, state="visible")
#             # if el.count() > 0:
#                 stat = el.first.text_content() 
#                 if 'Sudah Terdaftar' in stat:
#                     df.loc[i,'status'] = 'skip'
#                     log_message('sudah daftar')
#                     df.to_csv(namafile, index=False, sep=instance.pilsep.get())
#                     continue
#                 page.locator(".fa.fa-plus.text-success").click()
#                 df.loc[i,'status'] = 'done'

#                 j += 1
#                 time.sleep(0.5)

#             # else:
#             except PlaywrightTimeoutError:
#                 df.loc[i,'status'] = 'kosong'
#                 log_message('kosong')
#                 df.to_csv(namafile, index=False, sep=instance.pilsep.get())
#                 continue
            
#         except Exception as e:
#             df.loc[i, 'status'] = 'error'
#             log_message(e)
#             gagal +=1
#             if gagal > 3: break
#             df.to_csv(namafile, index=False,sep=instance.pilsep.get())
#             continue
            
#         # page.locator(".fa.fa-plus.text-success").click()
#         # page.get_by_role("link", name="Terpilih").click()
#         # page.locator(".d-flex.justify-content-between.px-2").first.click()

#         #i+= 1
#         if j > 20: 
#             time.sleep(1)
#             page.get_by_role("tab", name="Terpilih").click()
#             page.get_by_role("button", name="Tawarkan", exact=False).click()
#             # page.locator("#ptMeowOn6p1AEvFE > .modal-dialog > .modal-content > .modal-header > .btn-close").select_option("54")
#             page.locator("select.swal2-select").select_option(value="54")
#             page.get_by_role("button", name="Ya, Saya Yakin!").click()
#             page.get_by_role("button", name="Kosongkan", exact=False ).click()
#             page.get_by_role("button", name="Ya", exact=True).click()
#             time.sleep(2)
#             page.get_by_role("tab", name="Cari").click()
#             page.get_by_role("textbox", name="Cari").click()
#             df.to_csv(namafile, index=False, sep=instance.pilsep.get())
#             j=0
#             # break
#             continue


#     log_message('SLESE')


def _resolve_root_dir() -> Path:
    # Jika jalan dari main.exe (PyInstaller / frozen)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    # Jika jalan dari source: .../root/plugins/export.py -> parents[1] adalah .../root
    export_dir = Path(__file__).resolve().parent
    if export_dir.name == "plugins":
        return export_dir.parent

    # Fallback ke working directory saat run
    return Path.cwd().resolve()


def _klik_aman(locator, label: str, timeout: int = 10_000, opsional: bool = False) -> bool:
    try:
        locator.wait_for(state="visible", timeout=timeout)
        locator.click(timeout=timeout)
        return True
    except PlaywrightTimeoutError:
        if opsional:
            return False
        raise RuntimeError(f"Timeout saat menunggu/klik '{label}'.")
    except PlaywrightError as exc:
        if opsional:
            return False
        raise RuntimeError(f"Gagal klik '{label}': {exc}") from exc


def _export_undangan( instance,
    page: Page,
    namafile_tujuan: str = "hasil_mitra.xlsx",
    tunggu_sync_detik: float = 2.0,
    root_dir: Path | str | None = None,
) -> Path:
    base_dir = Path(root_dir).resolve() if root_dir is not None else _resolve_root_dir()
    base_dir.mkdir(parents=True, exist_ok=True)

    # 1. Cek login: klik SSO hanya jika tombolnya memang muncul
    # btn_sso = page.get_by_role("button", name="Masuk via SSO")
    # sudah_klik_sso = _klik_aman(btn_sso, "Masuk via SSO", timeout=3_000, opsional=True)
    # if sudah_klik_sso:
    #     page.wait_for_load_state("networkidle", timeout=15_000)

    # # 2. Navigasi menu
    # _klik_aman(page.locator("a").filter(has_text=re.compile(r"^Rekrutmen$")), "Menu Rekrutmen")
    # _klik_aman(page.locator("a").filter(has_text="Rekrutmen Periodik"), "Menu Rekrutmen Periodik")
    # _klik_aman(page.locator("a").filter(has_text="Pendaftar"), "Menu Pendaftar")
    # _klik_aman(page.get_by_role("link", name="Prestasi"), "Link Prestasi")

    # # 3. Tab (tanpa angka mati agar tidak jebol saat jumlah berubah)
    # tab_undangan = page.get_by_role("tab", name=re.compile(r"Daftar Undangan Terkirim", re.I))
    # _klik_aman(tab_undangan, "Tab Daftar Undangan Terkirim")

    # # 4. Sync Undangan
    # _klik_aman(page.get_by_role("button", name="Sync Undangan"), "Tombol Sync Undangan")
    # if tunggu_sync_detik > 0:
    #     time.sleep(tunggu_sync_detik)
    target_url = "https://sobat-api.bps.go.id"  #/recruitment/recruitment.v1.RecruitmentService/ListPrestigeRoster"
    # get req payload from reloading page
    instance.log_message('# Silakan klik balik tab 2','red_tag')
    captured_req, api_url, api_payload, api_headers = __get_headers(page, target_url=target_url, reload=False)

    # 5. Download via Playwright
    try:
        instance.log_message('Berhasil terdetect, downloading')
        with page.expect_download(timeout=30_000) as download_info:
            _klik_aman(page.get_by_role("button", name="Ekspor Excel"), "Tombol Ekspor Excel")
        download = download_info.value
    except Exception as exc:
        raise RuntimeError(f"Gagal menangkap download Excel: {exc}") from exc

    # 6. Simpan ke root/
    suggested = download.suggested_filename or ""
    target_path = base_dir / namafile_tujuan
    if target_path.suffix == "" and "." in suggested:
        target_path = target_path.with_suffix(Path(suggested).suffix.lower())

    try:
        download.save_as(str(target_path))
        if not target_path.exists() or target_path.stat().st_size == 0:
            raise RuntimeError(f"File hasil save_as kosong/tidak ada: {target_path}")
    except Exception as exc:
        raise RuntimeError(f"Gagal menyimpan file ke {target_path}: {exc}") from exc

    return target_path

ROOT_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)

def export_mitra(instance, var) -> None:
    '''Export/download mitra kelola-sobat progres penerimaan penawaran, pakai NonApprov. Silakan login kelola-sobat sampai menu tab undangan terkirim dan sudah sync, trus klik tab1'''
    instance.isdone=0
    p_instance, ctx, page = __get_playwright_page() #konek ke playwr
    try:
        file_hasil = _export_undangan(instance,
            page=page,
            namafile_tujuan="mitr.xlsx",
            tunggu_sync_detik=2.0,
            root_dir=ROOT_DIR,
        )
        # Upload manual di sini: pakai file_hasil.name + var tambahan kamu
        instance.log_message(f"Tersimpan di root: {file_hasil}",'green_tag')
        instance.isdone=1
    except Exception as err:
        page.screenshot(path=str(ROOT_DIR / "error_export.png"), full_page=True)
        raise