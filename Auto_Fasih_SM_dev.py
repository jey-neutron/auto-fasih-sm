# --- intro
import sys
import os
import argparse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),"core"))
import pluginloader, updater
EXE_VERSION = 'v3.2.0'
updater.MANIFEST_URL = "https://raw.githubusercontent.com/jey-neutron/auto-fasih-sm/masterv3/version.json"
# ---
import subprocess
import socket
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
import threading
import re
from tkinter import messagebox as msg  # Pastikan untuk mengimpor messagebox Tkinter
from PIL import Image, ImageTk
import json
import ctypes
from ctypes import wintypes
#import traceback
#import pyotp

try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except: 
    pass

if getattr(sys, "frozen", False):
    # Jika berjalan sebagai .exe -> ambil folder yang sama dengan file .exe
    _TARGET_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    # Jika berjalan sebagai .py -> ambil folder .py lalu naik 1 tingkat (parent folder)
    _SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    # _TARGET_DIR = os.path.dirname(_SCRIPT_DIR)
    _TARGET_DIR = _SCRIPT_DIR

def initlib(callback):
    # var global to store library var
    global datetime; global pd; global scrolledtext
    global np
    global playwright_instance; global sync_playwright; global browser; global page
    global icon; global PlaywrightError; global inspect
    # global TimeoutException
    # global webdriver; global Keys; 
    # global Select; global EC
    # global WebDriverWait; global By; 

    #  Library
    # from selenium import webdriver
    # from selenium.webdriver.common.keys import Keys
    # from selenium.common.exceptions import TimeoutException
    # from selenium.webdriver.support.ui import Select
    # from selenium.webdriver.support import expected_conditions as EC
    # from selenium.webdriver.support.ui import WebDriverWait
    # from selenium.webdriver.common.by import By
    from playwright.sync_api import sync_playwright
    from playwright._impl._errors import Error as PlaywrightError
    from tkinter import scrolledtext
    from datetime import datetime
    import pandas as pd
    import numpy as np
    from lzstring import LZString
    import qrcode
    import inspect
    icon = AutoApp.getassets('ikonku.ico', True)

    time.sleep(1)
    callback()

#####
# --- Bagian A: Membaca dan Menjalankan Skrip Relatif ---
def load_setting_file(instance, reload_core=True):
    """Load core.py + plugins/*.py dari luar exe. Return dict nama->fungsi (None kalau core gagal)."""
    for attempt in (1, 2):
        try:
            res = pluginloader.load_all(reload_core=reload_core)
            break
        except Exception as e:
            # core baru rusak? balikin file dari backup/ lalu coba sekali lagi
            if attempt == 1 and updater.rollback(pluginloader.find_base_dir()):
                continue
            msg.showerror("Error Aplikasi", f"File core/plugin gagal dimuat:\n{e}")
            return None
    if res.dev_files and not getattr(instance, 'admin_notified', False):
        msg.showinfo("Info Aplikasi", "Mode Admin Aktif, memakai file dev:\n" + "\n".join(res.dev_files))
        instance.admin_notified = True
    if res.errors:
        txt = "Plugin bermasalah (dilewati):\n" + "\n".join(res.errors)
        try: instance.log_message(txt, "red_tag")
        except Exception: msg.showwarning("Plugin", txt)
    return res.funcs

def get_assets_path():
    """Fungsi otomatis mencari folder 'assets' di direktori skrip atau induknya."""
    # Lokasi file skrip python saat ini
    current_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    
    # 1. Cek di direktori saat ini
    path_same_dir = os.path.join(current_dir, "assets")
    if os.path.exists(path_same_dir) and os.path.isdir(path_same_dir):
        return path_same_dir

    # 2. Cek di direktori induk (Parent Directory / naik 1 tingkat)
    parent_dir = os.path.dirname(current_dir)
    path_parent_dir = os.path.join(parent_dir, "assets")
    if os.path.exists(path_parent_dir) and os.path.isdir(path_parent_dir):
        return path_parent_dir

    # Jika tidak ditemukan di kedua tempat
    raise FileNotFoundError("Folder 'assets' tidak ditemukan di direktori skrip maupun induk!")


#####


# Main app
class AutoApp:
    def __init__(self, master):
        self.master = master
        # Palette Warna Modern Premium
        self.BG_MAIN = "#121214"       # Dark Background Utama
        self.BG_CARD = "#1A1A22"       # Background Kontainer / Card
        self.BG_INPUT = "#22222E"      # Background Field Input
        self.FG_MAIN = "#FFFFFF"       # Teks Utama
        self.FG_MUTED = "#8E8E9F"      # Teks Redup / Label
        self.ACCENT_BLUE_DARK = "#003380"   # Tombol Primer / Browser
        self.ACCENT_GREEN_DARK = "#00402E"   # Tombol Run / Sukses
        self.ACCENT_RED_DARK = "#660018"    # Tombol Berhenti / Error
        self.ACCENT_BLUE = "#3A86FF"   # Tombol Primer / Browser
        self.ACCENT_TEAL = "#00A378"   # Tombol Run / Sukses
        self.ACCENT_RED = "#FF003C"    # Tombol Berhenti / Error
        self.ACCENT_ORANGE = "#FF9F1C" # Tombol Pendukung
        self.BORDER_COLOR = "#2D2D3D"  # Warna Border

        # Bagian ini menggunakan opsi konfigurasi Tkinter dasar
        master.option_add('*TCombobox*Listbox.background', self.BG_CARD)
        master.option_add('*TCombobox*Listbox.foreground', self.FG_MAIN)
        master.option_add('*TCombobox*Listbox.selectBackground', self.ACCENT_BLUE)
        master.option_add('*TCombobox*Listbox.selectForeground', self.FG_MAIN)
        master.option_add('*TCombobox*Listbox.relief', 'flat') # Menghilangkan border pop-up
        master.option_add('*TCombobox*Listbox.borderWidth', 0) # Menghilangkan border pop-up

        
        # konfigurasi import fungsi dari get_data.py
        external_funcs = load_setting_file(self)
        if external_funcs is None:
            master.destroy(); return
        self.EXE_VERSION = EXE_VERSION
        self.bind_external(external_funcs)
        appver = external_funcs.get('ver')

        getconfigvar = external_funcs.get('configvar')
        self.BROWSER_TYPE = getconfigvar(self, var="BROWSER_TYPE")
        self.BROWSER_PATH = getconfigvar(self, var="BROWSER_PATH")
        self.CHROME_PORT = getconfigvar(self, var="CHROME_PORT")
        self.PORT = int(self.CHROME_PORT.rsplit(":", 1)[1])   # 9222
        
        # konfigurasi variabel
        usersso, passso, approv, msgsso, helper, linksaved, varinput = self.load_credentials() 
        self.helper = helper
        self.playwright_instance = None
        self.page = None
        self.ctx = None
        self.isdone = None
        self.pilsep = tk.StringVar(value=",")
        self.var1 = None #var kosong buat next if needed
        self.var2 = None #var kosong buat next if needed
        self.var_input = None
        self.stop_event = threading.Event() # Event untuk menghentikan thread
        self.thread = None
        self.is_detached = False

        # Konfigurasi jendela utama
        # self.master = master
        #master.iconbitmap("ikonku.ico")
        master.title(f"Auto-Fasih-SM {appver(self)}")
        master.iconbitmap(icon)
        master.geometry("480x800") # Ukuran awal yang sedikit lebih proporsional
        self.topmost_var = tk.BooleanVar(value=True)
        master.attributes("-topmost", True) # Selalu di atas
        self.context_menu = tk.Menu(master, tearoff=0)
        self.context_menu.add_checkbutton(label="Keep on top", variable=self.topmost_var, command=self.apply_topmost)
        master.bind_all("<Button-3>", self.show_context_menu)
        master.resizable(True, True) # Memungkinkan resize
        master.configure(bg=self.BG_MAIN)

        # Aktifkan menu klik kanan title bar (hanya berjalan di Windows)
        # self.setup_titlebar_topmost_menu(master)

        master.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Menambahkan frame utama untuk padding
        self.main_frame = tk.Frame(master, padx=15, pady=15, bg=self.BG_MAIN)
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        self.main_frame.pack_propagate(True) # Biarkan frame mengecil mengikuti konten yang tersisa

        # --- Variabel STATUS ---
        self.status_var = tk.StringVar(value="Welcome to the app!") if not usersso else tk.StringVar(value=f"Welcome to the app, {usersso}!")
        self.status_label = tk.Label(
            self.main_frame, 
            textvariable=self.status_var, 
            fg="#FFFFFF", 
            bg=self.ACCENT_BLUE, 
            font=('Segoe UI', 10, 'bold'), 
            anchor='w',
            padx=10,
            pady=6,
            bd=0
        )
        self.status_label.pack(fill=tk.X, pady=(0, 15))      

        # --- SECTION 0. Row user login intro ---
        row_frame = tk.Frame(self.main_frame, bg=self.main_frame.cget('bg'))
        row_frame.pack(fill=tk.X, pady=4)

        # --- Input Fields (Field 1: Username) ---
        self.create_input_field("Username SSO:", 'unameSSO', "username_entry", row_frame, value=usersso, width=10, label=False, horizon=True)
        # --- Input Fields (Field 2: Password) ---
        self.create_input_field("Password SSO:", 'password', "password_entry", row_frame, show='*', value=passso, width=10, label=False, horizon=True)
        
        # --- Input Fields (Field 3: Link) ---
        self.create_input_field("Link target:", "https://fasih-sm.bps.go.id/", "link_entry", row_frame, value=linksaved, label=False, horizon=True)
        
        # --- Tombol Baris 1: Buka Aplikasi & Buka Link ---
        self.btn_frame_1 = tk.Frame(self.main_frame, bg=self.BG_MAIN)
        self.btn_frame_1.pack(fill=tk.X, pady=(7, 5))

        self.btn_open_app = self.make_button(self.btn_frame_1, "Start Browser", self.open_browser, self.ACCENT_BLUE_DARK,self.FG_MUTED)
        self.btn_open_app.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))

        self.btn_open_link = self.make_button(self.btn_frame_1, "Goto Link", self.open_link_in_browser, self.ACCENT_BLUE_DARK, self.FG_MUTED)
        self.btn_open_link.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 5))

        self.btn_stop_app = self.make_button(self.btn_frame_1,'Stop Running', self.stop_thread, self.ACCENT_RED_DARK,self.FG_MUTED)
        self.btn_stop_app.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))
        # self.btn_stop_app.config(state=tk.DISABLED)
        self.set_button_disabled(self.btn_stop_app,disabled=True, active_bg=self.BG_INPUT)
        self.set_button_disabled(self.btn_open_link ,disabled=True, active_bg=self.BG_INPUT)

        # Separator
        tk.Frame(self.main_frame, height=3, bg=self.ACCENT_BLUE_DARK).pack(fill=tk.X, padx=15, pady=10)

        # HEADER SECTION 1 + 2
        # --- Container Baris untuk Tab Toggle ---
        tab_container = tk.Frame(self.main_frame, bg=self.main_frame.cget('bg'))
        tab_container.pack(fill=tk.X, pady=(10, 0))

        # --- SECTION 1 (HEADER Tab 1) ---
        self.toggle_btn_getlist = self.make_button(
            tab_container, "▶ Get List Data",
            command=lambda: self.toggle_section(self.func1_frame, self.toggle_btn_getlist, self.func2_frame, self.toggle_btn), 
            bg=self.BG_CARD, active_bg=self.FG_MUTED, anchor='center' # Center agar teks di tengah ala tab
        )
        self.toggle_btn_getlist.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))

        # --- SECTION 2 (HEADER Tab 2) ---
        self.toggle_btn = self.make_button(
            tab_container, "▶ Run Main Function", 
            command=lambda: self.toggle_section(self.func2_frame, self.toggle_btn, self.func1_frame, self.toggle_btn_getlist),
            bg=self.BG_CARD, active_bg=self.FG_MUTED, anchor='center'
        )
        self.toggle_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))

        # --- Tombol Baris 2: Fungsi 1 & Fungsi 2 ---
        # --- SECTION 1 pindah ke atas
        # self.toggle_btn_getlist = self.make_button(self.main_frame, "▶ Get List Data", 
        #                                             command= lambda: self.toggle_section(self.func1_frame, self.toggle_btn_getlist, self.func2_frame, self.toggle_btn), 
        #                                             bg=self.BG_CARD, active_bg=self.FG_MUTED, anchor='w'
        # )
        # self.toggle_btn_getlist.pack(fill=tk.X, pady=(10, 0))

        #self.func1_frame = tk.Frame(self.main_frame, bg=self.BG_CARD)
        self.func1_frame = tk.LabelFrame(
            self.main_frame, 
            padx=10, 
            pady=10, 
            bg=self.BG_CARD,
            fg=self.FG_MAIN,
            font=('Segoe UI', 9, 'bold'),
            bd=0, relief=tk.SOLID, highlightthickness=0
        )
        # self.func1_frame.pack(fill=tk.X, pady=(10, 3))
        self.create_input_field("Variabel Extra:", "Variabel opsional tambahan...", "var_input_entry0", self.func1_frame)
        self.create_input_field("Save Nama File:", "Nama_File.csv", "filename_listdata", self.func1_frame, value='data.csv')#, width=15, horizon=True)

        self.btn_frame_2 = tk.Frame(self.func1_frame, bg=self.BG_CARD)
        self.btn_frame_2.pack(fill=tk.X, pady=7)

        # Variabel kontrol untuk menyimpan nilai radiobutton yang dipilih
        self.vwrite = tk.IntVar(value=1)
        # Label untuk menampilkan hasil pilihan
        self.label_hasil = tk.Label(self.btn_frame_2, text="Write on csv?", bg=self.BG_CARD, fg=self.FG_MAIN, font=('Segoe UI', 9, 'bold'))
        self.label_hasil.pack(pady=5, side=tk.LEFT)
        # radio
        self.rw1= self.make_radio(self.btn_frame_2,'Rewrite',self.vwrite,1,
                                    self.update_label_vwrite,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rw1.pack(side=tk.LEFT, padx=(5, 2))
        self.rw2= self.make_radio(self.btn_frame_2,'Append',self.vwrite,0,
                                    self.update_label_vwrite,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rw2.pack(side=tk.LEFT, padx=2)

        # --- btn sep ---
        # Variabel kontrol untuk menyimpan nilai radiobutton sep csv yang dipilih
        self.label_sep = tk.Label(self.btn_frame_2, text=" separator csv:", bg=self.BG_CARD, fg=self.FG_MAIN, font=('Segoe UI', 9, 'bold'))
        self.label_sep.pack(pady=5, side=tk.LEFT)
        # radio
        self.rsep1= self.make_radio(self.btn_frame_2,',',self.pilsep,",",
                                    self.update_label_sep,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rsep1.pack(side=tk.LEFT, padx=(5, 2))
        self.rsep2= self.make_radio(self.btn_frame_2,';',self.pilsep,";",
                                    self.update_label_sep,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rsep2.pack(side=tk.LEFT, padx=2)

        # main btn func 1
        # self.btn_func_1 = self.make_button(self.btn_frame_2,'Get List Data',self.run_function_1, self.ACCENT_GREEN_DARK,self.FG_MUTED, pady=3)
        # self.btn_func_1.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0))
        self.btn_func_1 = self.make_button(self.func1_frame,'Get List Data',self.run_function_1, self.ACCENT_GREEN_DARK,self.FG_MUTED)
        self.btn_func_1.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0,0)) # 0 4

        # --- SECTION 2 : Input Fields Khusus Fungsi 2 (LabelFrame) --- pindah keatas header section 2 nya
        # self.toggle_btn = self.make_button(self.main_frame,"▶ Run Main Function",
        #                                     command= lambda: self.toggle_section(self.func2_frame, self.toggle_btn, self.func1_frame, self.toggle_btn_getlist),
        #                                     bg=self.BG_CARD, active_bg=self.FG_MUTED, anchor='w'
        # )
        # self.toggle_btn.pack(fill=tk.X, pady=(10, 0))

        self.func2_frame = tk.LabelFrame(
            self.main_frame, 
            #text="Parameter Fungsi 'Run Function'", 
            padx=10, 
            pady=10, 
            # bd=1, 
            # relief=tk.SOLID,
            bg=self.BG_CARD,
            fg=self.FG_MAIN,
            font=('Segoe UI', 9, 'bold'),
            bd=0, relief=tk.SOLID, highlightthickness=0
        )
        # self.func2_frame.pack(fill=tk.X, pady=(10, 3))

        # Menggunakan func2_frame sebagai parent untuk input ini
        self.placeholder_brs_mulai = "'0' (mulai dari awal), or '1-4', '0,3,4'"
        self.create_input_field("Baris Mulai:", self.placeholder_brs_mulai, "start_row_entry", self.func2_frame)

        # frame horizon nama file csv
        row_namafile = tk.Frame(self.func2_frame, bg=self.func2_frame.cget('bg'))
        row_namafile.pack(fill=tk.X, pady=2)
        # --- Input Fields (Field 3: Filename) ---
        self.create_input_field("Nama File:", "Nama_File.csv", "filename_entry", row_namafile, value='data.csv', width=15, horizon=True)
        # --- btn sep ---
        self.btn_frame_sep = tk.Frame(row_namafile, bg=self.func2_frame.cget('bg'))
        self.btn_frame_sep.pack(fill=tk.X, pady=0)

        # Variabel kontrol untuk menyimpan nilai radiobutton sep csv yang dipilih
        # self.pilsep = tk.StringVar(value=",")
        # Label untuk menampilkan hasil pilihan
        self.label_sep = tk.Label(self.btn_frame_sep, text="sep:", bg=self.BG_CARD, fg=self.FG_MAIN, font=('Segoe UI', 9, 'bold'))
        self.label_sep.pack(pady=0, side=tk.LEFT)
        # radio
        self.rsep1= self.make_radio(self.btn_frame_sep,',',self.pilsep,",",
                                    self.update_label_sep,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rsep1.pack(side=tk.LEFT, padx=(5, 2))
        self.rsep2= self.make_radio(self.btn_frame_sep,';',self.pilsep,";",
                                    self.update_label_sep,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rsep2.pack(side=tk.LEFT, padx=2)

        # rev combobox fungsi tambahan start ======
        # self.create_input_field("Input Tambahan:", "Input opsional... (cth: help)", "extra_input_entry", self.func2_frame, value=helper)
        self.extra_frame = tk.Frame(self.func2_frame, bg=self.func2_frame.cget('bg'))
        self.extra_frame.pack(fill=tk.X, pady=2)

        # 1. Label Input Tambahan
        tk.Label(
            self.extra_frame, 
            text="Fungsi Tambahan:", 
            width=14, 
            anchor='w', 
            bg=self.func2_frame.cget('bg'), 
            fg='#ffffff',
            font=('Segoe UI', 9, 'bold')
        ).pack(side=tk.LEFT)

        # 2. Widget Combobox (Dropdown)
        style = ttk.Style()
        style.theme_use('clam')  # perlu 'clam'/'alt', default 'vista'/'winnative' susah di-restyle
        style.configure("TCombobox",
            fieldbackground=self.BG_INPUT,
            background=self.BG_INPUT,
            foreground=self.FG_MAIN,
            arrowcolor=self.FG_MAIN,
            bordercolor=self.BORDER_COLOR,
            lightcolor=self.BG_INPUT,
            darkcolor=self.BG_INPUT,
            padding=4
        )
        style.map("TCombobox",
            fieldbackground=[('readonly', self.BG_INPUT)],
            foreground=[('readonly', self.FG_MAIN)],
            background=[('readonly', self.BG_INPUT)]
        )
        self.extra_input_entry = ttk.Combobox(
            self.extra_frame,
            font=('Segoe UI', 9),
            state="readonly",
            style="TCombobox"
        )
        self.extra_input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        self.extra_input_entry.bind("<<ComboboxSelected>>", self.on_select)

        # 3. Tombol Refresh Kecil
        self.refresh_btn = self.make_button(self.extra_frame,'🔄',self.refresh_dropdown_functions,
                                            self.BG_INPUT,self.FG_MUTED, padx=5, pady=0)
        self.refresh_btn.pack(side=tk.RIGHT)
        self.refresh_dropdown_functions() # run first time
        # end combobox ======
        self.create_input_field("Variabel Extra:", "Variabel opsional tambahan...", "var_input_entry", self.func2_frame, value=varinput)
        
        # Variabel kontrol untuk menyimpan nilai radiobutton yang dipilih
        self.val_approv = tk.IntVar(value=1)
        
        # Sub-container frame for inline radios to look cleaner
        self.radio_container = tk.Frame(self.func2_frame, bg=self.BG_CARD)
        self.radio_container.pack(fill=tk.X, pady=(8, 0))

        # Label untuk menampilkan hasil pilihan
        self.label_hasil2 = tk.Label(self.radio_container, text="Sekalian approve Fasih?", bg=self.BG_CARD, fg=self.FG_MAIN, font=('Segoe UI', 8, 'bold'))
        self.label_hasil2.pack(pady=5, side=tk.LEFT)
        # radio
        self.rb1= self.make_radio(self.radio_container,'True',self.val_approv,1,
                                    self.update_label,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rb1.pack(side=tk.LEFT, padx=(5, 2))
        self.rb2= self.make_radio(self.radio_container,'False',self.val_approv,0,
                                    self.update_label,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rb2.pack(side=tk.LEFT, padx=2)
        self.rb3= self.make_radio(self.radio_container,'Reject',self.val_approv,2,
                                    self.update_label,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rb3.pack(side=tk.LEFT, padx=2)
        self.rb4= self.make_radio(self.radio_container,'NonApprov',self.val_approv,99,
                                    self.update_label,self.ACCENT_GREEN_DARK,self.ACCENT_GREEN_DARK)
        self.rb4.pack(side=tk.LEFT, padx=2)

        # --- Tombol Baris 3: Close App & Exit App ---
        self.btn_frame_3 = tk.Frame(self.func2_frame, bg=self.BG_CARD)
        self.btn_frame_3.pack(fill=tk.X, pady=5)

        self.btn_func_2 = self.make_button(self.btn_frame_3,'Run Function',self.run_function_2, self.ACCENT_GREEN_DARK,self.FG_MUTED)
        self.btn_func_2.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        # self.btn_stop_app = tk.Button(
        #     self.btn_frame_3, 
        #     text="Stop Running", 
        #     command=self.stop_thread, 
        #     bg=self.ACCENT_RED, 
        #     fg=self.FG_MAIN,
        #     font=('Segoe UI', 9, 'bold'), 
        #     relief=tk.FLAT,
        #     activebackground="#C2002B",
        #     activeforeground=self.FG_MAIN,
        #     padx=10,
        #     pady=3,
        #     cursor="hand2"
        # )
        # self.btn_stop_app.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))

        # --- Log Area ---
        # style
        style.configure("Vertical.TScrollbar",
            background=self.BG_CARD,
            troughcolor=self.BG_MAIN,
            bordercolor=self.BORDER_COLOR,
            arrowcolor=self.FG_MUTED,
            relief=tk.FLAT
        )
        style.map("Vertical.TScrollbar", background=[('active', self.ACCENT_BLUE)])
        # 0. Container utk header log dan isi log
        # self.container = tk.Frame(self.main_frame, bg=self.BG_MAIN)
        # self.container.pack(fill=tk.BOTH, expand=True)
        self.log_container = tk.Frame(self.main_frame, bg=self.BG_MAIN)
        self.log_container.pack(fill=tk.BOTH, expand=True)
        self.recreate_log_ui(self.log_container)

        # Log pesan awal
        self.log_message("Aplikasi dimulai. Selamat datang!")
        self.log_message(f"Using akun {msgsso}")
        self.log_message(f"Pilih fungsi 'help' dan Run Function pada NonApprov untuk bantuan")
        # self.log_message(f"Path: {_SCRIPT_DIR}")
        # Set pilihan awal
        self.rw1.select()
        self.update_label_sep()
        self.update_label_vwrite()
        if approv == "nonapprov":
            self.rb4.select()
        else: self.rb1.select()
        self.update_label()

        self.master.bind_all("<Button-1>", self.on_global_click)
        master.after(1500, self.cek_update)

    def bind_external(self, funcs):
        global external_funcs, __mainfunc, __get_list_data, __loginsso, exclude_fun_list, __gotolink, __isdone, __core_check
        external_funcs = funcs
        __mainfunc = funcs.get('__mainfunc')
        __get_list_data = funcs.get('__get_list_data')
        __loginsso = funcs.get('__loginsso')
        __gotolink = funcs.get('__gotolink')
        __isdone = funcs.get('isdone')
        __core_check = funcs.get('__check_isdone')
        exclude_fun_list = funcs['help'](self)

    ## --- Menu klik kanan ---
    def show_context_menu(self, event):
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    def apply_topmost(self):
        aktif = self.topmost_var.get()
        self.master.attributes("-topmost", aktif)
        log_window = getattr(self, "log_window", None)
        if log_window:
            log_window.attributes("-topmost", aktif)

    ## --- Utility Function log area ---
    def create_log_area(self, parent):
        container = tk.Frame(parent, bg=self.BG_CARD)
        log_area = tk.Text(
            container, wrap=tk.WORD, height=20, font=('Consolas', 8),
            bg=self.BG_CARD, fg=self.FG_MAIN, insertbackground=self.FG_MAIN,
            bd=1, relief=tk.SOLID, highlightthickness=0
        )
        vbar = ttk.Scrollbar(container, orient="vertical", command=log_area.yview, style="Vertical.TScrollbar")
        log_area.config(yscrollcommand=vbar.set)
        vbar.pack(side=tk.RIGHT, fill=tk.Y)
        log_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        log_area.tag_config("red_tag", foreground=self.ACCENT_RED)
        log_area.tag_config("green_tag", foreground=self.ACCENT_TEAL)
        log_area.tag_config("orange_tag", foreground=self.ACCENT_ORANGE)
        log_area.tag_config("muted_tag", foreground=self.FG_MUTED)
        log_area.container = container
        # self.setup_text_style_bindings(log_area)  # untuk poin 3
        return log_area

    def recreate_log_ui(self, parent):
        # 1. Buat frame horizontal untuk menampung Label dan Tombol Clear
        log_header_frame = tk.Frame(parent, bg=self.BG_MAIN)
        log_header_frame.pack(fill=tk.X, pady=(5, 5))

        # 2. Label ditaruh di dalam log_header_frame (pack ke KIRI)
        tk.Label(log_header_frame, text="Log Aktivitas:", anchor='w', bg=self.BG_MAIN, fg=self.FG_MUTED, font=('Segoe UI', 9, 'bold')).pack(side=tk.LEFT, fill=tk.X)
        # 3. Tombol Clear ditaruh di dalam log_header_frame (pack ke KANAN)
        self.detach_btn = self.make_button(log_header_frame,'🔓',self.toggle_log_window,'#2a2a38',self.FG_MUTED, padx=5, pady=0)
        self.detach_btn.pack(side=tk.RIGHT, padx=5)
        
        clear_btn = self.make_button(log_header_frame,'🗑️',self.clear_log,'#2a2a38',self.FG_MUTED, padx=5, pady=0)
        clear_btn.pack(side=tk.RIGHT, padx=5)

        # Di dalam recreate_log_ui(self, parent), di samping detach_btn & clear_btn:
        update_btn = self.make_button(
            log_header_frame, '🔄 Cek Update', lambda: self.cek_update(silent=False),
            '#2a2a38', self.FG_MUTED, padx=5, pady=0
        )
        update_btn.pack(side=tk.RIGHT, padx=5)
        
        # Buat area log
        self.log_area = self.create_log_area(parent)
        self.log_area.container.pack(fill=tk.BOTH, expand=True) #added container
        self.setup_text_style_bindings(self.log_area)
        if self.is_detached: 
            self.log_area.config(font=('Consolas', 9))
            self._refresh_style_fonts(self.log_area)

    ## --- Utility Function modded detach log area ---
    def toggle_log_window(self):
        # Mencegah double klik
        self.detach_btn.config(state=tk.DISABLED)
        
        # 1. Ambil teks dan HAPUS DARI LAYOUT
        current_text = self.log_area.get("1.0", tk.END)
        self.log_container.pack_forget() # PENTING: ini yang mengembalikan ruang
        self.log_container.destroy()
        
        if not self.is_detached:
            # --- DETACH ---
            self.log_window = tk.Toplevel(self.master)
            self.log_window.title("Log Aktivitas")
            self.log_window.iconbitmap(icon)
            self.log_window.attributes("-topmost", self.topmost_var.get())
            self.log_window.protocol("WM_DELETE_WINDOW", self.toggle_log_window)
            
            # self.log_area = self.create_log_area(self.log_window)
            # self.detach_btn.config(text="Balik")
            target = self.log_window
            self.is_detached, text = True, "🔒"
            # self.log_area.config(font=('Consolas', 9))
            self.master.geometry("480x600")
        else:
            # --- ATTACH ---
            # self.log_area = self.create_log_area(self.main_frame)
            # self.detach_btn.config(text="Pisah")
            target = self.main_frame
            
            if hasattr(self, 'log_window') and self.log_window:
                self.log_window.destroy()
                self.log_window = None
            
            self.is_detached, text = False, "🔓"
            # self.log_area.config(font=('Consolas', 8))
            self.master.geometry("480x800")
        
        # 3. Pack ulang
        self.log_container = tk.Frame(target, bg=self.BG_MAIN)
        self.log_container.pack(fill=tk.BOTH, expand=True)
        self.recreate_log_ui(self.log_container)
        # self.log_area.pack(fill=tk.BOTH, expand=True)
        self.detach_btn.config(text=text, state=tk.NORMAL)
        self.log_area.insert(tk.END, current_text)
        self.log_area.see(tk.END)
        
        # 4. RESET LAYOUT (PENTING)
        self.main_frame.update() 
        self.detach_btn.config(state=tk.NORMAL)
    ##

    ## --update log control font
    def setup_text_style_bindings(self, text_widget):
        base = tkfont.Font(font=text_widget.cget("font"))

        def make_font(bold=False, italic=False):
            f = base.copy()
            f.configure(
                weight="bold" if bold else "normal",
                slant="italic" if italic else "roman"
            )
            return f

        # semua kombinasi bold x italic
        combos = {
            (False, False): None,
            (True,  False): make_font(True, False),
            (False, True):  make_font(False, True),
            (True,  True):  make_font(True, True),
        }
        for (b, i), f in combos.items():
            if f:
                text_widget.tag_configure(f"b{int(b)}i{int(i)}", font=f)

        # underline & strikethrough independen (bukan font, jadi aman ditumpuk)
        text_widget.tag_configure("underline", underline=True)
        text_widget.tag_configure("strike", overstrike=True)
        self._refresh_style_fonts(text_widget)  # bikin/refresh font tag sesuai font saat ini
        # self._bind_style_keys(text_widget)

        def current_flags(index):
            tags = text_widget.tag_names(index)
            return "b1" in "".join(tags) or False  # placeholder, dihitung ulang di bawah

        def has_tag(prefix, index):
            return any(t.startswith(prefix) for t in text_widget.tag_names(index))

        def get_bold_italic(index):
            # cek tag kombinasi yang sedang aktif di posisi awal seleksi
            for t in text_widget.tag_names(index):
                if t.startswith("b") and "i" in t:
                    bold = t[1] == "1"
                    italic = t[3] == "1"
                    return bold, italic
            return False, False

        def remove_all_bi_tags(start, end):
            for t in ["b0i0", "b1i0", "b0i1", "b1i1"]:
                text_widget.tag_remove(t, start, end)

        def apply_bi(bold, italic, start, end):
            for t in ["b1i0", "b0i1", "b1i1"]:
                text_widget.tag_remove(t, start, end)
            if bold or italic:
                text_widget.tag_add(f"b{int(bold)}i{int(italic)}", start, end)

        def toggle_bold(event=None):
            try:
                start, end = "sel.first", "sel.last"
                bold, italic = get_bold_italic(start)
                apply_bi(not bold, italic, start, end)
            except tk.TclError:
                pass
            return "break"

        def toggle_italic(event=None):
            try:
                start, end = "sel.first", "sel.last"
                bold, italic = get_bold_italic(start)
                apply_bi(bold, not italic, start, end)
            except tk.TclError:
                pass
            return "break"

        def toggle_simple(tag_name):
            def _toggle(event=None):
                try:
                    start, end = "sel.first", "sel.last"
                    if tag_name in text_widget.tag_names(start):
                        text_widget.tag_remove(tag_name, start, end)
                    else:
                        text_widget.tag_add(tag_name, start, end)
                except tk.TclError:
                    pass
                return "break"
            return _toggle
        
        text_widget.bind("<Control-b>", toggle_bold)
        text_widget.bind("<Control-i>", toggle_italic)
        text_widget.bind("<Control-u>", toggle_simple("underline"))
        text_widget.bind("<Control-Key-minus>", toggle_simple("strike"))  # Ctrl+- utk strikethrough
    
    def _refresh_style_fonts(self, text_widget):
        base = tkfont.Font(font=text_widget.cget("font"))
        def make_font(bold=False, italic=False):
            f = base.copy()
            f.configure(
                weight="bold" if bold else "normal",
                slant="italic" if italic else "roman"
            )
            return f
        for (b, i) in [(1,0), (0,1), (1,1)]:
            tag = f"b{b}i{i}"
            text_widget.tag_configure(tag, font=make_font(bool(b), bool(i)))

    def make_button(self, parent, text, command, bg, active_bg, anchor='center', padx=10, pady=1, width=None):
        return tk.Button(parent, text=text, command=command, bg=bg, fg=self.FG_MAIN,
            font=('Segoe UI', 7, 'bold'), relief=tk.FLAT, activebackground=active_bg,
            activeforeground=self.FG_MAIN, padx=padx, pady=pady, cursor="hand2", anchor=anchor, width=width)

    def make_radio(self, parent, text, var, value, cmd, select_color, active_bg):
        return tk.Radiobutton(parent, text=text, variable=var, value=value, indicatoron=0,
            command=cmd, bg=self.BG_INPUT, fg='#c7c7c7', selectcolor=select_color,
            activebackground=active_bg, activeforeground=self.FG_MAIN, relief=tk.FLAT,
            font=('Segoe UI', 8, 'bold'), padx=8, pady=3, cursor="hand2")
    
    # --- Utility Function untuk membuat field input berulang ---
    def create_input_field(self, label_text, placeholder, attr_name, parent, show='', value=False, width=None, label=True, horizon=False):
        frame = tk.Frame(parent, bg=parent.cget('bg'))
        if horizon:
            frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
        else:
            frame.pack(fill=tk.X, pady=4)
        
        # Menggunakan font dan layout yang lebih modern & bersih
        if label:
            tk.Label(
                frame, 
                text=label_text, 
                width=14, 
                anchor='w', 
                bg=parent.cget('bg'), 
                #fg=self.FG_MUTED if parent.cget('bg') == self.BG_MAIN else self.FG_MAIN,
                fg='#ffffff',
                font=('Segoe UI', 9, 'bold')
            ).pack(side=tk.LEFT)
        
        entry_kwargs = {
            'master': frame,
            'relief': tk.FLAT,
            'show': show,
            'bg': self.BG_INPUT,
            'fg': "#C7C7C7",
            'insertbackground': self.FG_MAIN,
            'font': ('Segoe UI', 9),
            'bd': 4
        }
        # Jika width ditentukan, masukkan ke parameter entry
        if width:
            entry_kwargs['width'] = width

        entry = tk.Entry(**entry_kwargs)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Simpan reference ke entry object
        setattr(self, attr_name, entry) 

        if value:
            # Jika ada VALUE asli, gunakan warna teks utama/terang
            entry.config(fg="#ffffff") # Sesuaikan dengan warna teks aktif Anda
            entry.insert(0, value)
        else:
            # Jika tidak ada value, isi dengan PLACEHOLDER dan warna abu-abu
            entry.config(fg="#C7C7C7")
            entry.insert(0, placeholder) # Menggunakan insert untuk placeholder
        
        # Event handler untuk menghapus placeholder saat fokus
        entry.bind('<FocusIn>', lambda event, e=entry, p=placeholder: self.clear_placeholder(e, p))
        entry.bind('<FocusOut>', lambda event, e=entry, p=placeholder: self.restore_placeholder(e, p))

        # --- Undo/Redo per kelompok (debounce 600ms) ---
        hist = {'stack': [(value if value else '', 0)], 'redo': [], 'timer': None, 'lock': False}

        def is_placeholder():
            return entry.get() == placeholder and str(entry.cget('fg')).lower() == '#c7c7c7'

        def commit():
            hist['timer'] = None
            if hist['lock'] or is_placeholder():
                return
            text = entry.get()
            if text != hist['stack'][-1][0]:
                hist['stack'].append((text, entry.index(tk.INSERT)))
                hist['redo'].clear()
                del hist['stack'][:-100]  # batasi 100 langkah

        def schedule(event=None):
            if hist['timer']:
                entry.after_cancel(hist['timer'])
            hist['timer'] = entry.after(600, commit)

        def flush_pending():
            if hist['timer']:
                entry.after_cancel(hist['timer'])
                commit()

        def apply_state(text, pos):
            hist['lock'] = True
            entry.delete(0, tk.END)
            entry.insert(0, text)
            entry.config(fg='#ffffff')
            entry.icursor(pos)
            hist['lock'] = False

        def undo(event=None):
            flush_pending()
            if len(hist['stack']) > 1:
                hist['redo'].append(hist['stack'].pop())
                apply_state(*hist['stack'][-1])
            return 'break'

        def redo(event=None):
            flush_pending()
            if hist['redo']:
                state = hist['redo'].pop()
                hist['stack'].append(state)
                apply_state(*state)
            return 'break'

        entry.bind('<KeyRelease>', schedule, add='+')
        entry.bind('<<Paste>>', lambda e: entry.after_idle(commit), add='+')
        entry.bind('<<Cut>>', lambda e: entry.after_idle(commit), add='+')
        for k in ('<Control-z>', '<Control-Z>'):
            entry.bind(k, undo)
        for k in ('<Control-y>', '<Control-Y>'):
            entry.bind(k, redo)

    # --toggle section frame
    def toggle_section(self, target_frame, target_button, other_frame, other_button):
        # 1. Jika frame yang diklik saat ini sedang terbuka, cukup tutup saja
        if target_frame.winfo_manager():
            target_frame.pack_forget()
            target_button.config(bg=self.BG_CARD, fg=self.FG_MAIN)
            target_button.config(text=target_button.cget("text").replace("▼", "▶"))

        # 2. Jika frame yang diklik sedang tertutup
        else:
            # Tutup frame pasangan terlebih dahulu jika dia sedang terbuka
            if other_frame.winfo_manager():
                other_frame.pack_forget()
                other_button.config(bg=self.BG_CARD, fg=self.FG_MAIN)
                other_button.config(text=other_button.cget("text").replace("▼", "▶"))

            # Tampilkan frame yang diklik tepat di bawah tombol pemicunya
            # target_frame.pack(fill=tk.X, pady=(5, 3), before=self.container)
            is_log_visible_in_same_window = (
                hasattr(self, 'log_container') and 
                self.log_container.winfo_manager() and 
                self.log_container.master == target_frame.master
            )

            if is_log_visible_in_same_window:
                target_frame.pack(fill=tk.X, pady=(5, 3), before=self.log_container)
            else:
                target_frame.pack(fill=tk.X, pady=(5, 3))
            target_button.config(bg="#3A3A45", fg="#ffffff")
            target_button.config(text=target_button.cget("text").replace("▶", "▼"))

    def set_button_disabled(self, btn, disabled: bool, active_bg):
        if disabled:
            btn.config(state=tk.DISABLED, bg="#3A3A45", fg="#777777", cursor="arrow")
        else:
            btn.config(state=tk.NORMAL, bg=active_bg, fg=self.FG_MAIN, cursor="hand2")

    # --refresh get_data.py
    def refresh_dropdown_functions(self):
        global external_funcs        
        try:
            sibuk = self.thread is not None and self.thread.is_alive()
            res = load_setting_file(self, reload_core=not sibuk)
            if not isinstance(res, dict):
                return
            self.bind_external(res)
            all_functions = [' (Input opsional...)']

            # Kita filter: hanya mengambil yang berupa fungsi/callable DAN bukan fungsi bawaan sistem (tidak diawali '_')
            # Jika 'res' berbentuk Module / Class Instance / Namespace Object
            HDR = "── "
            if isinstance(res, dict):
                groups = {}
                for key, val in res.items():
                    if not key.startswith('_') and callable(val) and key not in exclude_fun_list:
                        groups.setdefault(val.__module__, []).append(key)   # 'core' / 'plugins.mitra'
                for mod in sorted(groups, key=lambda m: (m != 'core', m)):  # core dulu, lalu plugin A-Z
                    nama = 'core.py' if mod == 'core' else mod.split('.')[-1] + '.py'
                    all_functions.append(f"{HDR}{nama} ──")
                    all_functions.extend(sorted(groups[mod]))
            # jika res adalah Objek / Module / Namespace -> need recode
                            
            # 3. Update nilai ke dalam Combobox
            self.extra_input_entry['values'] = all_functions

            # 4. Set otomatis ke fungsi pertama jika list tidak kosong
            if all_functions:
                self.extra_input_entry.current(0)
                if self.helper and self.helper in all_functions:
                    self.extra_input_entry.set(self.helper)
            else:
                self.extra_input_entry.set('') # Kosongkan jika tidak ada fungsi

        except Exception as e:
            exc_type, exc_obj, exc_tb = sys.exc_info()
            self.log_message(f"# Gagal memuat list fungsi: {str(exc_tb.tb_lineno)} {e} ", "red_tag")
    
    # --on select combobox
    def on_select(self, event):
        input_pil = self.extra_input_entry.get()
        if input_pil.startswith("── "):                      # header, bukan fungsi
            self.extra_input_entry.set(getattr(self, "_last_pick", ' (Input opsional...)'))
            return
        self._last_pick = input_pil
        fungsi_asli = external_funcs.get(input_pil)
        
        if input_pil == ' (Input opsional...)':
            self.log_message('Tidak menggunakan input fungsi tambahan')
        elif fungsi_asli:
            # Ambil docstring menggunakan __doc__
            docstring = fungsi_asli.__doc__
            self.log_message(message=f"Deskripsi fungsi: \n'{docstring}'\n" if docstring else "Tidak ada deskripsi pada fungsi terpilih.", tag="green_tag")
        else:
            self.log_message(message="Fungsi tidak ditemukan.", tag= "red_tag")

    # --click biar focus out
    def on_global_click(self, event):
        widget = event.widget
        
        # Skip kalau klik terjadi di luar main window (misal: popdown combobox, 
        # yang berupa Toplevel/Listbox terpisah)
        try:
            top = widget.winfo_toplevel()
        except AttributeError:
            return
        except tk.TclError:
            return
        if top != self.master:
            return
        
        # Skip untuk widget yang emang butuh pegang fokus sendiri
        cls = widget.winfo_class()
        if cls in ("Entry", "TEntry", "TCombobox", "Text", "Listbox"):
            return
        
        self.main_frame.focus_set()


    # --update untuk radiobtn sep
    def update_label_sep(self):
        """Fungsi yang dipanggil saat radiobutton sep diklik."""

        match self.pilsep.get():
            case ",":
                self.log_message(f"- Separator csv terpilih: Comma (default)")
            case ";":
                self.log_message(f"- Separator csv terpilih: Semicolon (utk yg excel Indonesia)")
        pass           

    # --update untuk radiobtn
    def update_label(self):
        """Fungsi yang dipanggil saat radiobutton approval diklik."""

        match self.val_approv.get():
            case 1:
                self.log_message(f"- Approval terpilih: Ya, sekalian diapprove")
            case 0:
                self.log_message(f"- Approval terpilih: Gausa diapprove")
            case 2: 
                self.log_message(f"- Approval terpilih: Reject")
            case 99:  
                self.log_message(f"- Approval terpilih: Bukan approval")
        pass

    # --update untuk radiobtn vwrite
    def update_label_vwrite(self):
        """Fungsi yang dipanggil saat radiobutton write csv diklik."""
        filenama = self.filename_listdata.get()
        def _csv_exists(filename="data.csv"):
            a = os.path.join(_TARGET_DIR, filename)
            for candidate in (
                os.path.join(_TARGET_DIR, filename),
                os.path.join(_TARGET_DIR, "dist", filename),
                os.path.join(_TARGET_DIR, "core", filename),
                os.path.join(_TARGET_DIR, "plugins", filename),
            ):
                if os.path.isfile(candidate):
                    return True
            return False
        if self.vwrite.get() == 1:
            self.log_message(f"- Write csv terpilih: Rewrite")
            self.rw1.config(fg=self.FG_MAIN)
            self.rw2.config(fg=self.FG_MUTED)
        else:
            self.rw2.config(fg=self.FG_MAIN)
            self.rw1.config(fg=self.FG_MUTED)
            if _csv_exists(filenama):
                self.log_message(f"- Write csv terpilih: Append to {filenama}")
            else:
                self.log_message(f"{filenama} tidak ditemukan, harap pilih 'Rewrite'", tag="red_tag")
        pass

    def clear_placeholder(self, entry, placeholder):
        if entry.get() == placeholder:
            entry.delete(0, tk.END)
            entry.config(fg=self.FG_MAIN)
            # Jika ini field password, kembalikan 'show'
            if entry.cget('show') == '*':
                pass # Tetap tampilkan '*'

    def restore_placeholder(self, entry, placeholder):
        if not entry.get():
            entry.insert(0, placeholder)
            entry.config(fg='#8E8E9F')
            # Jika ini field password, hilangkan 'show'
            if entry.cget('show') == '*':
                pass # Tetap tampilkan '*'

    # --- change status var function ---
    def change_status(self, new_status, color="blue"):
        self.status_var.set(new_status)
        # Menyesuaikan penamaan warna ke palette baru
        color_map = {
            "blue": self.ACCENT_BLUE,
            "green": self.ACCENT_TEAL,
            "red": self.ACCENT_RED
        }
        actual_color = color_map.get(color, color)
        self.status_label.config(fg="white", bg=actual_color)

    # --- load user ---
    def load_credentials(self):
        '''return username, password, pil_approval, message_sso, helper_func, link, var_input'''
        try:
            # if getattr(sys, 'frozen', False):
            #     current_dir = os.path.dirname(sys.executable)
            # else:
            #     current_dir = os.path.dirname(os.path.abspath(__file__))
            path1 = os.path.join(_TARGET_DIR, 'tempuser.txt')
            path2 = os.path.join(_TARGET_DIR, 'tempuserJN.txt')
            path = path2 if os.path.exists(path2) else (path1 if os.path.exists(path1) else None)

            #if not os.path.exists(path1):
            if not path:
                template_data = {
                    "NOTE": "Template tempuser.txt untuk load akun SSO. Hapus baris jika tidak perlu load!",
                    "username": "jey.neutron",
                    "password": "pass",
                    "pil_approval": "nonapprov",
                    "helper_func": "",
                    "link": "https://fasih-sm.bps.go.id",
                    "var_input" : ""
                }
                path_default = path1
                with open(path_default, 'w', encoding='utf-8') as f:
                    json.dump(template_data, f, indent=4)
                    
                # self.log_message("Template tempuser.txt berhasil dibuat. Silakan isi datanya!")
                # msg.showinfo("Info Aplikasi", "Template tempuser.txt berhasil dibuat")
                return False, False, False, "Dummy", False, False, False

            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
                # Fungsi pembantu untuk memastikan nilai tidak kosong/hanya spasi
                def clean_val(val):
                    if isinstance(val, str) and val.strip() == "":
                        return False
                    return val if val is not None else False

                # Ambil data dan bersihkan langsung
                username = clean_val(data.get("username"))
                password = clean_val(data.get("password"))
                pil_approval = clean_val(data.get("pil_approval"))
                helper_func = clean_val(data.get("helper_func"))
                link = clean_val(data.get("link"))
                var_input = clean_val(data.get("var_input"))
                
                return username, password, pil_approval, "Loaded", helper_func, link, var_input
        except Exception as e:  
            # self.log_message(f'Gagal load sso saved ({e})')
            msg.showerror("Error Aplikasi", f"Gagal load sso saved ({e})")
            print(f'Gagal load sso saved ({e})') ###############
            pass
        # return "jey.neutron", "password", "approv1", "Default", "Input_Tambahan"
        return False, False, False, "Default", False, False
    
    # --- Log Message Function ---
    def log_message(self, message, tag=None):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_area.insert(tk.END, f"[{timestamp}]", tag)#'muted_tag')
        self.log_area.insert(tk.END, f" {message}\n", tag)
        self.log_area.see(tk.END) # Scroll otomatis ke bawah

    # --- Stop Thread Function ---
    def stop_thread(self):
        self.stop_event.set() # Kirim sinyal untuk berhenti

    # --- Clear log message ---
    def clear_log(self):
        # Hapus dari index '1.0' (awal) sampai 'end' (akhir)
        # self.isdone = 1
        self.log_area.delete('1.0', "end")
        self.log_message("Cleared! Aplikasi dimulai. Selamat datang!")

        if self.vwrite.get() == 1:
            self.log_message(f"- Write csv terpilih: Rewrite")
        else:
            self.log_message(f"- Write csv terpilih: Append")

        if self.val_approv.get() == 1:
            self.log_message(f"- Approval terpilih: Ya, sekalian diapprove")
        else :
            self.log_message(f"- Approval terpilih: Gausa diapprove")

    # --- Get path os or url path on folder assets ---
    @staticmethod
    def getassets(namafile, ospath = False):
        from pathlib import Path
        try:
            assets_folder = get_assets_path()
            html_file_path = os.path.join(assets_folder, namafile)
            html_url = Path(html_file_path).as_uri()
            if ospath: return html_file_path
            return html_url
        
        except: return None

    # --- Browser App Functions ---
    def open_browser(self):
        self.set_button_disabled(self.btn_open_link, disabled=False, active_bg=self.ACCENT_BLUE_DARK)
        self.log_message("Perintah: Membuka browser.")
        try:
            if self.playwright_instance is None:
                self.playwright_instance = sync_playwright().start()

                if self.BROWSER_TYPE == "firefox":
                    self.browser = self.playwright_instance.firefox.launch(
                        headless=False, executable_path=self.BROWSER_PATH or None)
                    self.page = self.browser.new_page()
                    self.page.goto(self.getassets('index.html'))
                    self.change_status("STATUS: Browser Ready", color="green")
                    self.log_message("Ready for action.")
                    self.log_message("Silakan klik ulang bila ada yang stuck/ingin reconnect")
                    return

            try:
                self.log_message("Mengecek browser yang terbuka...")
                self.browser = self.playwright_instance.chromium.connect_over_cdp(self.CHROME_PORT)
                ctx = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
                self.ctx=ctx

                # Cari tab kerja yang bukan index.html; jika cuma ada UI, buat tab baru
                ui_asset = self.getassets('index.html') or ""
                work_page = None
                for pg in ctx.pages:
                    u = pg.url or ""
                    if u and not u.startswith("file://") and "index.html" not in u.lower():
                        work_page = pg
                        break
                if work_page is None:
                    work_page = ctx.new_page()

                self.page = work_page

                # Buka/pakai tab UI terpisah tanpa menimpa tab kerja & tanpa go_back()
                ui_page = None
                for pg in ctx.pages:
                    u = pg.url or ""
                    if ui_asset and u.startswith(ui_asset):
                        ui_page = pg
                        break
                if ui_page is None:
                    ui_page = ctx.new_page()
                    if ui_asset:
                        ui_page.goto(ui_asset, wait_until="domcontentloaded", timeout=15000)

                # try:
                #     work_page.bring_to_front()
                # except Exception:
                #     pass

                self.change_status("STATUS: Browser Ready", color="green")
                self.log_message("Berhasil terhubung ke browser (tab UI dipisah dari tab kerja)!")
                self.log_message("Ready for action. Pakai aja tab pertama!",'green_tag')
                self.log_message("Silakan klik ulang bila ada yang stuck/ingin reconnect")

            except PlaywrightError:
                self.log_message("Browser not found. Open new...")
                exe = self.BROWSER_PATH or ("chrome.exe" if self.BROWSER_TYPE == "chrome" else "chromium.exe")
                subprocess.Popen(
                    f'start "" "{exe}" --remote-debugging-port={self.PORT} --user-data-dir="C:\\chrometemp"',
                    shell=True,
                )
                port_siap = False
                deadline = time.monotonic() + 20
                while not port_siap and time.monotonic() < deadline:
                    try:
                        with socket.create_connection(("127.0.0.1", self.PORT), timeout=2):
                            port_siap = True
                    except (ConnectionRefusedError, socket.timeout, OSError):
                        time.sleep(0.5)

                if not port_siap:
                    self.log_message("Gagal terhubung ke Chrome. Pastikan port 9222 tidak diblokir.", "red_tag")
                    self.change_status("STATUS: Browser not terhubung", color="red")
                    return

                self.browser = self.playwright_instance.chromium.connect_over_cdp(self.CHROME_PORT)
                ctx = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
                self.ctx=ctx
                self.page = ctx.pages[0] if ctx.pages else ctx.new_page()
                ui_page = ctx.new_page()
                ui_asset = self.getassets('index.html')
                if ui_asset:
                    ui_page.goto(ui_asset, wait_until="domcontentloaded", timeout=15000)
                # try:
                #     self.page.bring_to_front()
                # except Exception:
                #     pass
                self.change_status("STATUS: Browser Ready", color="green")
                self.log_message("Berhasil terhubung ke browser baru!")
                self.log_message("Ready for action. Pakai tab yg pertama!",'green_tag')
                self.log_message("Silakan klik ulang bila ada yang stuck/ingin reconnect")

        except Exception as e:
            self.change_status("STATUS: Browser Error", color="red")
            self.log_message(f"ERROR: Gagal membuka browser. ({str(e).split('Stacktrace:')[0]})", tag="red_tag")

    def close_port_9222(self):
        try:
            # 1. Cari PID yang menggunakan port 9222 lewat netstat
            # result = subprocess.check_output('netstat -ano | findstr :9222', shell=True).decode()
            result = subprocess.check_output(f'netstat -ano | findstr :{self.PORT}', shell=True).decode()
            # Ambil semua angka PID yang ada di baris akhir netstat
            pids = set(re.findall(r'\s+(\d+)\s*$', result, re.MULTILINE))
            
            # 2. Kill masing-masing PID tersebut secara spesifik
            for pid in pids:
                if pid != "0": # Pastikan bukan system process
                    subprocess.Popen(f'taskkill /F /PID {pid}', shell=True)
            self.log_message("Chrome di port 9222 berhasil ditutup.")
        except Exception:
            # Jika port 9222 memang sudah mati/tidak ditemukan, netstat akan error (ignore saja)
            self.log_message("Tidak ada Chrome aktif di port 9222.")

    def close_browser(self):
        self.log_message("Perintah: Menutup browser.")
        self.change_status("STATUS: Browser Ditutup", color="blue")
        # Simulasikan pekerjaan
        # if self.driver:
        #     self.driver.quit()
        #     self.driver = None
        if self.playwright_instance:
            #
            if self.BROWSER_TYPE == "firefox" and self.browser:
                try: self.browser.close()
                except Exception: pass
            #
            try:
                self.playwright_instance.stop()
            except Exception as e:
                self.log_message(f"Gagal menghentikan instance: {e}")
            finally:
                # PENTING: Setel ulang menjadi None agar bisa di-start ulang nanti
                self.playwright_instance = None 
                self.browser = None
                self.page = None
        if self.BROWSER_TYPE != "firefox":
            self.close_port_9222()
        self.log_message("Browser telah ditutup.")

    # Menangani tombol close (X) pada jendela Tkinter agar bersih
    def on_closing(self, tunggu=0):
        if tunggu == 0 and getattr(self, "closing", False):
            return
        self.closing = True
        sibuk = self.thread is not None and self.thread.is_alive()
        if sibuk:
            self.stop_event.set()
            if tunggu < 30:  # beri waktu maks 15 detik
                self.change_status("STATUS: Menghentikan proses...", color="red")
                self.master.after(500, self.on_closing, tunggu + 1)
                return
        if self.playwright_instance:
            try:
                self.playwright_instance.stop()
            except Exception:
                pass
        self.master.destroy()
        if sibuk:
            os._exit(0)  # thread masih nyangkut, paksa keluar
        sys.exit(0)

    def open_link_in_browser(self):
        link = (self.link_entry.get() or "").strip()
        if not link or link == "https://fasih-sm.bps.go.id/survey-xx":
            self.log_message("PERINGATAN: Link belum diisi atau masih placeholder.", tag="red_tag")
            return
        if not link.startswith(("http://", "https://")):
            link = "https://" + link

        if self.thread and self.thread.is_alive():
            self.log_message("ERROR: Masih ada proses yang berjalan.", "red_tag")
            return

        if "bps.go.id" in link and ("sso" in link or "accounts" in link):
            if self.username_entry.get() in ["Masukkan Username...", "jey.neutron", "unameSSO", ""]:
                self.log_message("ERROR: Goto Link dibatalkan. Username tidak valid.", "red_tag")
                return

        self.stop_event.clear()
        self.change_status("STATUS: Menuju link...", color="blue")
        self.log_message(f"Target link: {link}")

        if callable(__gotolink):
            def _worker():
                pg = __gotolink(
                    self,
                    link,
                    username=self.username_entry.get(),
                    password=self.password_entry.get(),
                )
                def _after_ui():
                    if pg is not None:
                        self.page = pg
                        if "fasih-sm.bps.go.id" in link:
                            self.log_message("Silakan memilih survei sendiri sampai ke halaman list tabel data.")
                        self.log_message("Target link ready, waiting your action...", tag="green_tag")
                        self.change_status("STATUS: Target link ready, waiting your action...", color="green")
                    else:
                        self.change_status("STATUS: Error membuka link", color="red")
                self.master.after(0, _after_ui)

            self.thread = threading.Thread(target=_worker, daemon=True)
            self.thread.start()
        else:
            self.log_message("ERROR: Fungsi __gotolink belum tersedia di core.py.", "red_tag")

    # --- Login SSO Function ---
    # pindah ke get_data.py

    # --- Function 1 ---
    def run_function_1(self):
        #self.btn_stop_app.config(state=tk.NORMAL)
        self.set_button_disabled(self.btn_stop_app,disabled=False, active_bg=self.ACCENT_RED)
        # check thread
        if self.thread and self.thread.is_alive():
            self.log_message("ERROR: Running __get_list_data dibatalkan. Masih ada proses yang berjalan.", "red_tag")
            return
        self.stop_event.clear() #reset signal
        #
        self.isdone = 0
        try:
            self.log_message("Perintah: Memulai Get list data...")
            self.change_status("STATUS: Getting list data...", color="blue")
            
            if self.vwrite.get() == 1:
                mode = 'w'
            elif self.vwrite.get() == 0:
                mode = 'a'
            var_input = self.var_input_entry0.get()
            if var_input == "Variabel opsional tambahan..." or var_input == "" or var_input == None: var_input =1
            # func1
            filenama = self.filename_listdata.get()
            if filenama and not filenama.lower().endswith(".csv"):
                filenama += ".csv"
            self.thread = threading.Thread(target=__get_list_data, args=(self, filenama, mode, self.pilsep.get(),var_input))
            self.thread.start()
        except Exception as e:
            self.isdone = 1
            self.log_message(f"ERROR: {e}...", tag="red_tag")
        # Mulai pengecekan berkala apakah sudah selesai
        self.check_isdone()    

    # --- Penunjang function 2 ---
    def parse_input(self, input_str):
        """Mengubah string input seperti "5-10, 2, 12" menjadi list integer: [2, 5, 6, 7, 8, 9, 10, 12]. Return list idx, dan True jika hanya 1 nilai"""
        if not input_str.strip():
            return [], False  # Kembalikan list kosong jika input kosong

        # Cek apakah ada koma atau tanda minus
        has_comma = "," in input_str
        has_dash = "-" in input_str
        is_single_value = not (has_comma or has_dash)

        target_rows = set()
        parts = input_str.split(",")

        for part in parts:
            part = part.strip()
            if "-" in part:
                try:
                    start_str, end_str = part.split("-")
                    start, end = int(start_str.strip()), int(end_str.strip())
                    if start >= 0 and end >= 0 and start <= end:
                        target_rows.update(range(start, end + 1))
                except ValueError:
                    continue
            else:
                try:
                    num = int(part)
                    if num >= 0:
                        target_rows.add(num)
                except ValueError:
                    continue

        return sorted(list(target_rows)), is_single_value

    # --- Function 2 ---
    def run_function_2(self):
        # self.btn_stop_app.config(state=tk.NORMAL)
        self.set_button_disabled(self.btn_stop_app,disabled=False, active_bg=self.ACCENT_RED)
        # check thread
        if self.thread and self.thread.is_alive():
            self.log_message("ERROR: Running Function dibatalkan. Masih ada proses yang berjalan.", "red_tag")
            return
        self.stop_event.clear() #reset signal
        #
        self.isdone = 0
        self.log_message("Perintah: Memulai running function...")
        self.change_status("STATUS: Running data...", color="blue")

        # Ambil input spesifik untuk Fungsi 2 ###### VAR HERE
        start_row = self.start_row_entry.get()
        filename = self.filename_entry.get()
        extra_input = self.extra_input_entry.get()
        var_input = self.var_input_entry.get()

        # Validasi sederhana untuk baris mulai
        if (start_row == self.placeholder_brs_mulai) and (self.val_approv.get() == 99):
            target_rows = 0
            start_row = 0
            is_single_val = False
        else:            
            target_rows, is_single_val = self.parse_input(start_row)
            # target_rows = int(start_row)
        # try:
        #     if target_rows < 0:
        #         raise ValueError
        # except ValueError:
        #     self.isdone = 1
        #     self.change_status("STATUS: Running batal", color="blue")
        #     self.log_message(f"ERROR: Fungsi 2 dibatalkan. Baris Mulai '{start_row}' harus berupa angka positif.", "red_tag")
        #     self.log_message(f"Pilih 'NonApprov' jika bukan fungsi terkait approval Fasih", "red_tag")
        #     return

        self.log_message(f"--- Detail Fungsi 2 ---")
        self.log_message(f"Eksekusi Baris: {start_row}")
        self.log_message(f"Nama File: {filename}")
        self.log_message(f"Input Tambahan: {extra_input}")

        if extra_input == " (Input opsional...)" or extra_input.strip() == "":
            self.log_message("Catatan: Tidak ada fungsi tambahan yang dipilih.")
            extra_input_fun = None 
            self.isdone = 1
        else:
            try:
                # external_funcs = load_setting_file(self)
                extra_input_fun = external_funcs.get(extra_input)
                self.log_message(f"Modul '{extra_input}' sukses diimpor, loading")
            except Exception as e:
                self.log_message( f"ERROR: Terjadi kesalahan saat import modul/file: {e}", tag="red_tag")

        try:
            if self.val_approv.get() == 99:
                if var_input == "Variabel opsional tambahan..." or var_input == "" or var_input == None: var_input =1
                self.thread = threading.Thread(target=extra_input_fun, args=(self,var_input))
            elif extra_input == "__get_list_data" or extra_input == "__mainfunc":
                self.log_message(f"ERROR: Fungsi 2 dibatalkan. Input tambahan invalid.", "red_tag")
                return
            else:
                if self.val_approv.get() == 1:
                    cekapprove = True
                elif self.val_approv.get() == 0:
                    cekapprove = False
                elif self.val_approv.get() == 2:
                    cekapprove = "Reject"
                self.thread = threading.Thread(target=__mainfunc, args=(self, filename, cekapprove, target_rows, is_single_val, extra_input_fun, self.pilsep.get()))
            self.thread.start()

        except Exception as e:
            self.isdone = 1
            self.log_message(f"ERROR: {e}...", tag="red_tag")

        # Mulai pengecekan berkala apakah sudah selesai
        self.check_isdone()
        
    # check is done function
    def check_isdone(self):
        if callable(__core_check):  # logika ada di core.py
            __core_check(self)
            return
        # fallback utk core.py lama
        if self.isdone == 0:
            self.master.after(1000, self.check_isdone)
        else:
            if callable(__isdone):
                if self.page:
                    __isdone(self, page=self.page, output=True, navigate_ui=True, ctx=self.ctx)
                else:
                    __isdone(self, page=None, output=True, navigate_ui=True)
            else:
                self.log_message("ERROR: Fungsi __isdone belum tersedia di core.py.", "red_tag")
            # if self.page:
            #     # return to idx done
            #     self.page.goto(self.getassets('index.html'))
            #     self.page.evaluate("document.body.setAttribute('data-status', 'done')")
            #     # add go back if already done if any page open
            #     history_length = self.page.evaluate("window.history.length")
            #     if history_length > 1:
            #         try:
            #             self.page.go_back(timeout=3000)
            #         except Exception:
            #             pass
            #     else: pass
            # self.log_message(f"Running program berhasil diproses. Cek file output", tag="green_tag")
            # self.change_status("STATUS: DONE! Running selesai", color="green")
            # self.set_button_disabled(self.btn_stop_app,disabled=True, active_bg=self.BG_INPUT)

    # check update app ver
    def cek_update(self, silent=True):
        base = pluginloader.find_base_dir()
        def hasil(items, is_silent=silent): self.master.after(0, lambda: self._tawarkan_update(items, base, silent))
        def gagal(e):
            if not silent: self.master.after(0, lambda: msg.showerror("Update", f"Gagal cek update:\n{e}"))

        if self.var_input_entry.get() == 'test':
            dummy_items = [{
                "kind": "plugin",
                "name": "mitra.py",
                "local": "v1.0.0",
                "remote": "v1.0.1",
                "url": "https://raw.githubusercontent.com/jey-neutron/auto-fasih-sm/masterv2/get_data.py",
                "sha256": "0" * 64,  # sengaja dibuat beda agar batal saat apply (aman, tidak menimpa file asli)
            }]
            # base = pluginloader.find_base_dir() or os.getcwd()
            # self._tawarkan_update(dummy_items, base, silent=False)
            hasil(dummy_items, is_silent=False)
        else:
            updater.check_async(base, EXE_VERSION, hasil, gagal)

    def _tawarkan_update(self, items, base, silent):
        if not items:
            if not silent: msg.showinfo("Update", "Sudah versi terbaru")
            return
        daftar = "\n".join(f"- {i['name']}: {i['local']} -> {i['remote']}" for i in items)
        if not msg.askyesno("Update tersedia", f"{daftar}\n\nPasang sekarang?"): return
        try:
            updated, exe_item = updater.apply(items, base, log=self.log_message)
            if exe_item:                       # exe baru: download -> restart otomatis
                updater.stage_exe_and_restart(exe_item, base, log=self.log_message)
                self.master.destroy(); return
            self.refresh_dropdown_functions()
            msg.showinfo("Update", "Selesai:\n" + "\n".join(updated))
        except Exception as e:
            msg.showerror("Update gagal", str(e))


def jalankan_aplikasi():
    splash = tk.Tk()
    splash.title("Loading")
    # Atur ukuran dan posisi di tengah layar
    lebar, tinggi = 400, 180
    layar_lebar = splash.winfo_screenwidth()
    layar_tinggi = splash.winfo_screenheight()
    x = (layar_lebar // 2) - (lebar // 2)
    y = (layar_tinggi // 2) - (tinggi // 2)
    splash.geometry(f'{lebar}x{tinggi}+{x}+{y}')
    splash.overrideredirect(True) # Tanpa bingkai
    
    # Modern Dark styling for splash screen
    splash.configure(bg="#22222E")
    # Kolom 0 dan 1 (tempat gambar & teks) akan membagi ruang sama rata secara horizontal
    splash.grid_columnconfigure(0, weight=0)
    splash.grid_columnconfigure(1, weight=1)

    # Tambahkan weight=1 pada baris sebelum dan sesudah konten agar terdorong secara vertikal
    splash.grid_rowconfigure(0, weight=1)  # Ruang kosong atas
    splash.grid_rowconfigure(1, weight=0) 
    splash.grid_rowconfigure(
        2, weight=0
    )  # Baris 1 (Konten Gambar & Judul) -> ketat sesuai isi
    splash.grid_rowconfigure(
        3, weight=0
    )  # Baris 2 (Konten Loading) -> ketat sesuai isi
    splash.grid_rowconfigure(4, weight=1)  # Ruang kosong bawah

    try:
        img_ico = Image.open(AutoApp.getassets('ikonku.ico', ospath=True))
        # Ubah ukuran gambar jika ikon terlalu kecil/besar
        img_ico = img_ico.resize((40, 40), Image.Resampling.LANCZOS)
        img_tampil = ImageTk.PhotoImage(img_ico)

        # Masukkan gambar ke dalam Label Tkinter
        label_gambar = tk.Label(splash, image=img_tampil, bg="#22222E")

    except Exception as e:
        # Label teks cadangan jika file .ico tidak ditemukan
        label_gambar = tk.Label(splash, text="🤖", font=('Segoe UI', 22, 'bold'), fg="#3A86FF", bg="#22222E")

    label_gambar.pack(pady=(10,0))
    label_gambar.grid(row=1, column=0, pady=(0, 0), padx=(40, 5))

    label_teks = tk.Label(splash, text="Auto-Fasih-SM", font=('Segoe UI', 22, 'bold'), fg="#3A86FF", bg="#22222E")#.pack(pady=(0, 0))
    label_teks.grid(row=1, column=1, pady=(0, 0), padx=(0, 40))
    tk.Label(splash, text="Sedang Memuat Aplikasi...", font=('Segoe UI', 9), fg="#c7c7c7", bg="#22222E").grid(row=2, column=0, columnspan=2, pady=(0, 10))#.pack(pady=(0, 10))
    
    # Styling modern progressbar
    style = ttk.Style()
    style.theme_use('clam')
    style.configure(
        "Modern.Horizontal.TProgressbar", 
        foreground="#3A86FF", 
        background="#3A86FF", 
        thickness=4, 
        bordercolor="#22222E", 
        troughcolor="#1A1A22"
    )
    
    progress = ttk.Progressbar(splash, mode="indeterminate", length=220, style="Modern.Horizontal.TProgressbar")
    # progress.pack(pady=10)
    progress.grid(row=3, column=0, columnspan=2, pady=(0, 0))
    progress.start(15)

    tk.Label(splash, text="By: jey.neutron", font=('Segoe UI', 8, 'italic'), fg="#c7c7c7", bg="#22222E").grid(row=4, column=0, columnspan=2, padx=1, pady=(0, 10))#.pack(padx=1, pady=(0, 10))

    def pindah_ke_utama():
        """Fungsi untuk menutup splash dan buka aplikasi utama."""
        try:
            progress.stop()
            splash.destroy()
            
            # Mencoba membuka aplikasi utama
            # root_utama = tk.Toplevel()
            root_utama = tk.Tk()
            app = AutoApp(root_utama)
            root_utama.mainloop()
            
        except Exception as e:
            exc_type, exc_obj, exc_tb = sys.exc_info()
            # Menampilkan pesan error ke pengguna lewat pop-up dialog
            msg.showerror("Error Aplikasi", f"Gagal membuka aplikasi utama:\n{e}, lineno: {exc_tb.tb_lineno}")
            
            # Opsional: Mencetak detail error ke terminal untuk debugging
            # print("Detail Error:")
            # traceback.print_exc()
            
            # Menutup splash screen agar program benar-benar berhenti
            # splash.destroy()
            if root_utama: root_utama.destroy()

    # Jalankan proses berat di THREAD TERPISAH agar UI tidak membeku
    thread = threading.Thread(target=initlib, args=(lambda: splash.after(0, pindah_ke_utama),))
    thread.start()

    splash.mainloop()

# ====== MODE TERMINAL (--cli) ======
def jalankan_terminal():
    import inspect, urllib.request
    from types import SimpleNamespace
    from colorama import Fore, init

    init(autoreset=True)
    warna = {"red_tag": Fore.LIGHTRED_EX, "green_tag": Fore.LIGHTGREEN_EX, "orange_tag": Fore.YELLOW}

    def log(teks, tag=None, *_, **__):
        print(f"{warna.get(tag, '')}{teks}")

    def abaikan(*_, **__):
        pass

    def isi(nilai):   # pengganti widget Entry/StringVar
        return SimpleNamespace(get=lambda: nilai)

    res = pluginloader.load_all()
    core = sys.modules["core"]
    for err in res.errors:
        log(f"ERROR: {err}", "red_tag")

    def buatapp(varlist,namafile,varmain='',sep=',', msg='RUNNING'):
        log(f'--- {msg} DATA ON {namafile} | {varlist} ---','orange_tag')
        return SimpleNamespace(
            log_message=log, change_status=log, set_button_disabled=abaikan,
            log_area=SimpleNamespace(insert=abaikan, see=abaikan),
            getassets=AutoApp.getassets,
            btn_stop_app=None, BG_INPUT=None, isdone=0, stop_event=threading.Event(),
            var_input_entry0=isi(varlist), filename_entry=isi(namafile),
            var_input_entry=isi(varmain), pilsep=isi(sep),
        )

    def konek():
        return res.funcs["__get_playwright_page"]()   # (playwright, context, tab kerja)

    def buka_browser(link):
        try:
            p, _, page = konek()
            print("Terhubung ke browser yang sudah ada.")
        except RuntimeError:
            print("Belum ada browser, membuka baru...")
            exe = core.BROWSER_PATH or "chrome.exe"
            port = int(core.CHROME_PORT.rsplit(":", 1)[1])
            subprocess.Popen(
                f'start "" "{exe}" --remote-debugging-port={port} --user-data-dir="C:\\chrometemp" "{link}"',
                shell=True,
            )
            for _ in range(15):
                time.sleep(1)
                try:
                    p, _, page = konek()
                    break
                except RuntimeError:
                    pass
            else:
                sys.exit("Gagal konek ke browser.")
        try:
            # tab ini juga yang nanti dipakai Get List Data
            if not page.url.startswith(link):
                page.goto(link, wait_until="domcontentloaded")
        except Exception as e:
            print("Buka halaman manual:", str(e)[:100])
        finally:
            p.stop()

    def tunggu_halaman(link):
        print("Silakan login, lalu buka:", link)
        cocok = 0
        while cocok < 3:   # harus stabil 3 detik, supaya tidak tertipu redirect SSO
            time.sleep(1)
            try:
                with urllib.request.urlopen(core.CHROME_PORT + "/json/list", timeout=3) as r:
                    tab = json.load(r)
                ada = any(t.get("type") == "page" and t.get("url", "").startswith(link) for t in tab)
            except OSError:
                ada = False
            cocok = cocok + 1 if ada else 0

    def jalankan_getlist(app):
        file_csv = app.filename_entry.get().strip()
        var = app.var_input_entry0.get().strip()
        sep = app.pilsep.get().strip()
        #
        mulai = time.time()
        res.funcs["__get_list_data"](app, file_csv, "w", sep, var)
        return os.path.exists(file_csv) and os.path.getmtime(file_csv) >= mulai - 2

    def jalankan(app, namafun, *args):
        """Jalankan fungsi core/plugin apa pun. 'instance' diisi otomatis."""
        fn = res.funcs.get(namafun)
        if not fn:
            print(f"Fungsi '{namafun}' tidak ada di core/plugins")
            return None
        sig = inspect.signature(fn)
        if next(iter(sig.parameters), None) == "instance":
            args = (app, *args)
        try:
            sig.bind(*args)   # cek parameter sebelum dijalankan
        except TypeError as e:
            print(f"Parameter '{namafun}' tidak cocok ({e}). Bentuknya: {namafun}{sig}")
            return None
        return fn(*args)

    FILE_CSV = "rlu.csv"
    VAR_FUNC1 = "test:10"          # '' / 'getall' / 'getall:51' on getlistdata
    # VAR_FUNC2 = ""                   # var extra on mainfunc
    LINK = "http://127.0.0.1:8000"   # halaman tujuan setelah login

    # try open browser, wait user refresh page, listen on linkpost, getlistdata, then seedata    
    app = buatapp(varlist= VAR_FUNC1, namafile= FILE_CSV, msg='GETTING LIST')
    buka_browser(link=LINK)
    tunggu_halaman(link=LINK)
    # if jalankan_getlist(app):
    #     jalankan(app, 'seedata', '') #namafunc, *params
    # else:
    #     print("Get list data gagal, fungsi tidak dijalankan.")
    jalankan_getlist(app)
    time.sleep(3)

    app2 = buatapp(varlist= VAR_FUNC1, namafile= 'rlk.csv', msg='GETTING LIST')
    jalankan_getlist(app2)
    
    app3 = buatapp(varlist= '', namafile= 'merged.csv', msg='MERGING')
    jalankan(app3,'merge_csv_files','row:rlk.csv,rlu.csv')



if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", action="store_true", help="Jalankan di terminal")
    args = parser.parse_args()

    if args.cli:
        jalankan_terminal()
    else:
        jalankan_aplikasi()
