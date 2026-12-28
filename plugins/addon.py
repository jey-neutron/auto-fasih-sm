# =====================================================================
# plugins/addon.py  -- Fungsi tambahan (QR, mail merge, kurs, otp, seedata)
# Taruh file ini di folder plugins/ (di samping exe). Fungsi publik (tanpa awalan _) otomatis muncul di dropdown.
# =====================================================================
PLUGIN_VERSION = 'v1.0.3'

import json
import os
import textwrap
from datetime import datetime
import pandas as pd
import qrcode
from PIL import Image, ImageDraw, ImageFont

from core import (
    isdone,
)

def genQR(instance=None, var='', namafile='', pathfolder = ''):
    '''Membuat QR code dari variable yg diisikan'''
    instance.isdone = 0
    try:
        namafile = 'qrcode.png' if namafile == '' else str(namafile).replace(" ", "_") + '.png'
        path_simpan = os.path.join(namafile) if pathfolder=='' else os.path.join(pathfolder, namafile)
        var = str(var)
        if var=='':
            return 'Isi_QR_code_kosong'
        
        # Buat QR Code
        qr = qrcode.QRCode(box_size=10, border=2)
        qr.add_data(var)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        img.save(path_simpan)

        # Kembalikan path lengkap untuk disimpan di Excel baru (gunakan double backslash untuk Word)
        path_absolut = os.path.abspath(path_simpan)
        instance.log_message(f'Nama file: {namafile}')
        instance.log_message(f'Isi QR: {var}')
        instance.log_message(f'Tersimpan di path: {path_absolut}','green_tag')
        instance.isdone=1
        return path_absolut.replace("\\", "\\\\")
    except Exception as e:
        instance.log_message(f'Err: {e}','red_tag')

def gen_mergemail(instance, var, nama=None, data_qr=None, cfg={}, output_name=''):
    """Mail merge dari template png mengikuti cfg/config dan isian berdasarkan csv"""
    if nama == None and data_qr==None and cfg == {}: 
        # init read dict from config.txt next ======
        return None
    try:
        # Load background RGBA agar warna QR terkunci hitam-putih
        img = Image.open(cfg["bg_path"]).convert("RGBA")
        draw = ImageDraw.Draw(img)
        font = ImageFont.truetype(cfg['font_type'], cfg["font_size"])
    except Exception as e:
        instance.log_message(f"GAGAL LOAD FILE! Detail: {e}", "red_tag")
        return False

    x1, y1, w_box, h_box = cfg["text_box"]
    # 1. Bersihkan String Nama
    nama_clean = str(nama).strip().upper()
    lebar_teks_asli = draw.textlength(nama_clean, font=font)
    
    # Gunakan textwrap dengan width lebih besar agar kata tidak terpotong per huruf
    if lebar_teks_asli > w_box:
        nama_final = nama_clean
        if len(nama_clean) > 35:
            nama_potong = nama_clean[:35]
            words = nama_potong.split()
            if len(words) > 1:
                all_but_last = " ".join(words[:-1])
                nama_final = f"{all_but_last} {words[-1][0]}."
            else:
                nama_final = nama_clean[:20] # Fallback jika hanya 1 kata panjang
            # Jika lebih dari 35 karakter, paksa potong lebih pendek agar otomatis jadi 2 baris yang seimbang
        lines = textwrap.wrap(nama_final, width=20)
    else:
        # Jika di bawah 35 karakter, berikan ruang lebar agar tetap aman dalam 1 baris
        lines = textwrap.wrap(nama_clean, width=30)
    text_to_draw = "\n".join(lines)
    
    x_center = img.width / 2  
    y_floor = y1  
    y_start = y1 - (cfg["font_size"] * (len(lines) - 1) + 20)
    
    # UBAH: Menggunakan anchor="ma" (Middle-Top) dikombinasikan dengan hitungan y_start dinamis di atas
    draw.text((x_center, y_start), text_to_draw, fill="black", font=font, anchor="ma", align="center")

    # 3. Gambar QR Code (Hitam-Putih Bersih)
    qr = qrcode.make(data_qr).convert("RGBA") 
    qr_width = cfg["qr_box"][2]
    qr_height = cfg["qr_box"][3]
    qr = qr.resize((qr_width, qr_height))
    
    qx = cfg["qr_box"][0] + (qr_width - qr.size[0]) #// 2
    qy = cfg["qr_box"][1] + (qr_height - qr.size[1]) #// 2
    img.paste(qr, (qx, qy), mask=qr)
    
    # Simpan instan dalam hitungan milidetik
    final_img = img.convert("RGB")
    # instance.log_message(f"Sukses Generate: {output_name}")
    if output_name == '':
        output_name = 'export_kartu.png' 
    else:
        os.makedirs('export_kartu', exist_ok=True)
        output_name = os.path.join('export_kartu', output_name)
    final_img.save(output_name)
    return True

def getkurs(instance, var):
    '''Convert kurs data dari IDR.json hasil dari api web exchangerate-api.com [Pake "NonApprov"] [https://v6.exchangerate-api.com/v6/API-KEY/latest/IDR]'''
    instance.isdone = 0
    filename = instance.filename_entry.get()
    try:
        import json
        import csv
        # Membaca file JSON
        with open(filename, 'r') as f:
            data = json.load(f)

        if data["result"] == "success":
            rates = data["conversion_rates"]
            last_update = data["time_last_update_utc"]
            date_obj = datetime.strptime(data["time_last_update_utc"][:16].strip(), "%a, %d %b %Y")

            # Menulis ke file CSV
            with open('IDR.csv', 'w', newline='') as f_csv:
                writer = csv.writer(f_csv)
                writer.writerow(["Info", f"Last Update: {last_update}"])
                writer.writerow(["kurs", date_obj.strftime("%B")])
                # write idr n usd first
                for code in ['IDR','USD']:
                    if code in rates:
                        # Rumus konversi balik karena base-nya IDR
                        rate_to_idr = 1 / rates[code]
                        writer.writerow([code, round(rate_to_idr, 2)])
                # other
                filteredkurs = [code for code in rates.keys() if code not in ["USD", "IDR"]]
                for code in filteredkurs:
                    if code in rates:
                        # Rumus konversi balik karena base-nya IDR
                        rate_to_idr = 1 / rates[code]
                        writer.writerow([code, round(rate_to_idr, 2)])
                
            instance.log_message(f"Selesai! Data rapi sudah ada di: IDR.csv")
        else:
            instance.log_message("Data JSON tidak valid.")
    except Exception as e:
        instance.log_message(f'ERROR: {e}', tag="red_tag")
        instance.isdone = 1
        return
    
    instance.log_message("Done. Please check the csv", tag="green_tag")
    instance.isdone = 1

def getotp(instance, var=''):
    """Generate OTP code or return user details based on 'var' value dari file 'tempsso.txt'. Buat file 'tempsso.txt' jika belum ada."""
    instance.isdone = 0
    import pyotp
    namafile = instance.filename_entry.get()

    try:
        # 1. Membaca dan memvalidasi file JSON
        with open(namafile, "r", encoding="utf-8") as f:
            data_string = f.read().strip()
            # Membungkus data dengan tanda kurung siku agar menjadi valid JSON Array
            valid_json = f"[{data_string.rstrip(',')}]"
            users = json.loads(valid_json)

        # Kondisi 1: Jika var kosong atau berisikan string "1" (sebagai string)
        # Catatan: Jika ingin mengecek angka 1 (integer), gunakan: str(var) in ["1", ""] atau var in ["1", "", 1]
        if var == "" or var == 1:
            # Mengambil daftar id dan username dari semua user
            list_user = [
                f"ID: {u.get('id')}, Username: {u.get('username')}"
                for u in users
            ]
            hasil_text = "\n".join(list_user)
            instance.log_message(f"Daftar User:\n{hasil_text}")
            instance.log_message("Pilih ID user dan masukkan di Variabel Extra.",'red_tag')
            return list_user  # Mengembalikan data id dan username

        # Kondisi 2: Jika var diisi dengan ID tertentu (misal "1", "2", "3", dst)
        target_id = str(var)
        user_terpilih = None

        # Mencari user yang sesuai dengan ID
        for user in users:
            if user.get("id") == target_id:
                user_terpilih = user
                break

        # Kondisi 3: Jika ID ditemukan di dalam file JSON
        if user_terpilih:
            username = user_terpilih.get("username", "")
            password = user_terpilih.get("password", "")
            secret_key = user_terpilih.get("secret_key", "")

            # Cek apakah secret_key tersedia untuk generate OTP
            if secret_key:
                totp = pyotp.TOTP(secret_key)
                otp_code = totp.now()
            else:
                otp_code = "[Secret Key Kosong]"

            # Log pesan sesuai permintaan: username, pass, dan otp
            instance.log_message(
                f"User Terpilih:\nUsername: {username}\nPass: {password}\nOTP: {otp_code}",'green_tag'
            )
            return otp_code

        # Kondisi 4: Jika id diinput tapi tidak terdaftar di JSON
        else:
            instance.log_message(
                "ID tidak ditemukan! Silakan masukkan ID yang sesuai."
            )
            return None

    except FileNotFoundError:
        # template_data = {
        #     "id": "1",
        #     "username": "jey.neutron",
        #     "password": "password",
        #     "secret_key": ""
        # }
        # current_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
        # with open(current_dir, 'w', encoding='utf-8') as f:
        #             json.dump(template_data, f, indent=4)
        instance.log_message(f"Error: File {namafile} tidak ditemukan. Silakan buat 'tempsso.txt' atau minta admin.", 'red_tag')
    except json.JSONDecodeError:
        instance.log_message("Error: Format file teks/JSON tidak valid.", 'red_tag')
    except Exception as e:
        instance.log_message(f"Error: {str(e)}", 'red_tag')
    finally:
        instance.isdone = 1

import json
import os
import pandas as pd

def seedata(instance, var):
    '''Get detail data pada csv/json/txt raw dan index data terpilih [Pake "NonApprov" ya], limit char 4000 if json. Var blm digunain'''
    instance.isdone = 0
    filename = instance.filename_entry.get().strip()
    try:
        idx = int(instance.start_row_entry.get())
    except Exception:
        idx = 0

    ext = os.path.splitext(filename)[1].lower()
    instance.log_message(f"Getting detail data {filename} ({ext or 'unknown'}) on index {idx}...")

    try:
        if ext == ".json":
            with open(filename, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, list):
                item = raw[idx]
                instance.log_message(f"\n{json.dumps(item, indent=2, ensure_ascii=False, default=str)}")
            elif isinstance(raw, dict):
                for k in ("searchData", "data", "items", "rows"):
                    if isinstance(raw.get(k), list):
                        instance.log_message(f"\n{json.dumps(raw[k][idx], indent=2, ensure_ascii=False, default=str)}")
                        break
                else:
                    instance.log_message(f"\n{json.dumps(raw, indent=2, ensure_ascii=False, default=str)}")
            else:
                instance.log_message(f"\n{raw}")

        elif ext == ".txt":
            with open(filename, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    payload = parsed[idx]
                else:
                    payload = parsed
                instance.log_message(f"\n{json.dumps(payload, indent=2, ensure_ascii=False, default=str)}")
            except json.JSONDecodeError:
                # limit = int(var) if str(var).isdigit() else 4000
                limit=4000
                snippet = text[idx:idx + limit] if idx > 0 and idx < len(text) else text[:limit]
                instance.log_message(f"\n{snippet}")

        else:
            df = pd.read_csv(filename, sep=instance.pilsep.get())
            instance.log_message(f"\n{df.loc[idx]}")

    except Exception as e:
        instance.log_message(f'ERROR: {e}', tag="red_tag")
        instance.isdone = 1
        return

    instance.log_message("Done. Please enlarge the window")
    instance.isdone = 1
    # isdone(instance, page=instance.page, output=None, navigate_ui=True)

def reset_statuswork(instance, var):
    """Cek file CSV & kolom status_work, lalu kosongkan isinya jika ada minimal 1 nilai TRUE / 'True' / True."""
    instance.isdone = 0
    filename = instance.filename_entry.get().strip()
    sep = instance.pilsep.get()

    try:
        if not filename or not os.path.isfile(filename):
            raise FileNotFoundError(f"File '{filename}' tidak ditemukan.")

        df = pd.read_csv(filename, sep=sep, dtype=str, keep_default_na=False)
        if "status_work" not in df.columns:
            raise KeyError("Kolom 'status_work' tidak ada di CSV.")

        if df["status_work"].str.strip(" '\"").str.upper().eq("TRUE").any():
            df["status_work"] = ""
            df.to_csv(filename, sep=sep, index=False)
            instance.log_message("Berhasil: Kolom 'status_work' telah dikosongkan.")
        else:
            instance.log_message("Info: Tidak ada nilai TRUE, CSV tidak diubah.")
    except Exception as e:
        instance.log_message(f"ERROR: {e}", tag="red_tag")
    finally:
        instance.isdone = 1
