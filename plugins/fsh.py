# =====================================================================
# plugins/fsh.py  -- Fasih-SM (assignment, tandai wilayah, getdata*)
# Taruh file ini di folder plugins/ (di samping exe). Fungsi publik (tanpa awalan _) otomatis muncul di dropdown.
# =====================================================================
PLUGIN_VERSION = 'v1.0.2'

import json
import random
import time
import pandas as pd
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

# fungsi inti dari core.py
from core import (
    __check_stop,
    __get_headers,
    __get_playwright_page,
    __run_api_request,
    isdone,
)

# Function to get assignment by responsibility
def get_jml_assignment (instance, var):
    '''Get report progress jumlah assignment berdasarkan user (ppl/pml) berdasarkan responsibility (misal region), kemudian export ke csv. '''
    instance.isdone=0
    try:
        p_instance, ctx, page = __get_playwright_page() #konek ke playwr
        target_url = "https://fasih-sm.bps.go.id/app/api/analytic/api/v1/user-progress/progress-users-by-role"
        # get req payload from reloading page
        instance.log_message('# Silakan klik REKAP PETUGAS trus PPL/PML trus tombol refresh di sebelah pencarian (bukan refresh page)', 'red_tag')
        captured_req, api_url, api_payload, api_headers = __get_headers(page, target_url=target_url, reload=False)
        
        all_rows = []
        current_page = 0
        while True:
            __check_stop(instance)
            page.goto(instance.getassets('index.html'))
            page.evaluate("document.body.setAttribute('data-status', 'running')")

            # mod req
            api_payload['page'] = current_page # 1 2 3 dst sampe ada response terakhir 'last' is true

            # get response first load
            instance.log_message(f'# Getting data on page {current_page}')
            resp = __run_api_request(instance, ctx, "post", api_url, target_id=None, payload=api_payload, headers=api_headers)
            # resp = json.loads(response_json)
            if resp is None:
                raise ValueError("API tidak mengembalikan data (Response is None)")

            # 1. lanjut if ada data
            if 'success' in resp and resp['success'] in [True,'true']:
                data_block = resp.get("data", {})
                content = data_block.get("content", [])
                # Jika content kosong, hentikan loop
                if not content:
                    break
                # 2. Loop per email pencacah
                for item in content:
                    # if item.get("isPencacah") in [True,'true']:
                    if item.get("roleName") == "Pencacah":
                        email = item.get("email")
                        
                        # 3. Loop regionSummary untuk mengambil region code & breakdown
                        # for region in item.get("regionSummary", []):
                        for region in (item.get("regionSummary") or []):
                            region_code = region.get("regionCode")
                            region_total = region.get("total")
                            
                            # for status_item in region.get("statusBreakdown", []):
                            for status_item in (region.get("statusBreakdown") or []):
                                all_rows.append({
                                    "email": email,
                                    "regionCode": region_code,
                                    "regionTotal": region_total,
                                    "status": status_item.get("status"),
                                    "count": status_item.get("count")
                                })
                                
                # Cek kondisi berhenti pagination
                if data_block.get("last", False) is True:
                    instance.log_message("# Sudah mencapai halaman terakhir.")
                    break
                # Jika belum halaman terakhir, lanjut ke page berikutnya
                current_page += 1
            
            else:
                instance.log_message(f"API mengembalikan success: false pada halaman {current_page}", 'red_tag')
                # raise ValueError(resp['message'])
                raise ValueError(resp.get('message', 'Terjadi kesalahan tanpa pesan dari server'))
                
            # Jeda tipis-tipis (politeness policy) agar server tidak mendeteksi serangan
            time.sleep(random.uniform(1.5, 5.0))

            # except requests.exceptions.RequestException as e:
            #     print(f"Terjadi kesalahan koneksi: {e}")
            #     break
                
        # Convert ke Pandas DataFrame dan Export ke CSV
        if all_rows:
            # rename
            filename = instance.filename_entry.get()
            if filename and not filename.lower().endswith(".csv"):
                filename += ".csv"
            filenamemod = 'pencacah_summary_paginated.csv' if filename == 'data.csv' else filename
            # export
            df = pd.DataFrame(all_rows)
            df.to_csv(filenamemod, index=False, sep=instance.pilsep.get())
            instance.log_message(f"# Berhasil! Data dari semua halaman telah diexport ke '{filenamemod}'", 'green_tag')
        else:
            instance.log_message("# Tidak ada data yang berhasil dikumpulkan.")

        # with open("resp.json", "w", encoding="utf-8") as f:
        #     json.dump(response_json, f, indent=4, ensure_ascii=False)
        # instance.log_message('exportedddddddddddddddddd')

    except Exception as e:
        import sys
        exc_type, exc_obj, exc_tb = sys.exc_info()
        instance.log_message(f"# Terjadi error di thread get_jml_assignment on line: {str(exc_tb.tb_lineno)} {str(e).split('Stacktrace:')[0]} ", "red_tag")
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

def tandaiwil(instance, var=''): 
    '''Tandai wilayah sebagai tutup maupun buka. Need csv with column 'idsubsls' dg list idsubsls yg mo ditandai. Pilih 'NonApprov'. Variabel extra bisa diisi dengan 'tutup' atau 'buka'. Login sebagai admin dan buka halaman assignment.'''
    instance.isdone = 0
    import re
    # read csv
    namafile = instance.filename_entry.get()
    df = pd.read_csv(namafile, sep=instance.pilsep.get())
    if 'idsubsls' not in df.columns:
        instance.log_message(f"Error: Column 'idsubsls' not found in csv file. Please check your csv file.", 'red_tag')
        instance.isdone = 1
        return
    if 'status_work' not in df.columns:
        df['status_work'] = ''
    if var != 'tutup' and var != 'buka':
        instance.log_message(f"Error: Invalid input. Please input 'tutup' or 'buka'.", 'red_tag')
        instance.isdone = 1
        return
    elif var == 'buka':
        btncek = 'Buka Wilayah'; 
    elif var == 'tutup':
        btncek = 'Tandai Selesai' #Listing

    # main
    instance.log_message(f"Start tandai wilayah sebagai {var}")
    instance.log_message(f"Pastikan ")
    p_instance, ctx, page = __get_playwright_page() #konek ke playwr
    page.get_by_role("button", name="Progress Penyelesaian Wilayah").click()
    for i in range(len(df)):
        __check_stop(instance)
        res = ''
        try:
            subsls = str(df.loc[i,'idsubsls'])
            time.sleep(0.5)
            # page.get_by_role("textbox", name="Cari wilayah...").click()
            page.get_by_role("textbox", name="Cari wilayah...").fill(subsls)
            time.sleep(0.5)
            # cek ada ga btn nya       
            bukawil = page.get_by_role("button").filter(has_text=re.compile(btncek, re.IGNORECASE))
            try:
                bukawil.first.wait_for(state="visible", timeout=5000)
                page.get_by_role("button", name=btncek).click()
                page.get_by_role("button", name=f"Ya, {btncek}").click()
            except PlaywrightTimeoutError:
                res = "done" #udah ditandain
                continue

            # cek status bukawil
            list_item = page.get_by_role("listitem").filter(has_text=re.compile("berhasil", re.IGNORECASE))
            try:
                list_item.first.wait_for(state="visible", timeout=10000)
                res = "done"
            except PlaywrightTimeoutError:
                res = "err, gagal"
        
        except Exception as e:
            res = str(e).split("\nCall log")[0]
            continue

        finally:
            # logging
            df.loc[i,'status_work'] = res#'done'
            instance.log_message(f"{i}, {btncek} {subsls}: {res}")#'done')
            df.to_csv(namafile, index=False, sep=instance.pilsep.get())

    instance.isdone = 1

def getdataAll(namafile = 'data_survey.json'):
    '''FUNCTION FOR GETTING DATA GENERAL SURVEY (mybe ada kendala, tpi sementara ini deh), PAKE APPROVAL FASIH (TRUE/FALSE)'''
    # Open the file and load its content
    with open(namafile, 'r') as file:
        df = json.load(file)
    dff = json.loads(df['data']['data'])['answers']
    dffT = {item["dataKey"]: item for item in dff}
    d = {}

    try:
        for key, value_dict in dffT.items():
            if 'master' in key:
                continue # Skip 'master' keys
            final_output_value = None # Initialize to None

            if 'answer' in value_dict:
                raw_answer = value_dict['answer']

                if isinstance(raw_answer, list):
                    extracted_item_strings = []
                    for item in raw_answer:
                        extracted_part_for_item = None
                        if isinstance(item, dict):
                            # 1. Special handling for 'maps.google.com' in label
                            if 'label' in item and item['label'] is not None and 'maps.google.com' in str(item['label']):
                                if isinstance(item.get('value'), dict):
                                    values_list = list(item['value'].values())
                                    if values_list:
                                        extracted_part_for_item = str(values_list)
                                    else:
                                        extracted_part_for_item = str(item['value']) # If dict is empty
                                else:
                                    extracted_part_for_item = str(item.get('value', ''))

                                extracted_item_strings.append(str(extracted_part_for_item))
                                break # Stop processing other items in this raw_answer list as per request

                            # 2. General 'label' extraction
                            elif 'label' in item and item['label'] is not None:
                                extracted_part_for_item = item['label']
                            # 3. General 'value' extraction
                            elif 'value' in item and item['value'] is not None:
                                if isinstance(item['value'], dict):
                                    nested_values = [str(v) for v in item['value'].values() if v is not None]
                                    extracted_part_for_item = ", ".join(nested_values) if nested_values else str(item['value'])
                                else:
                                    extracted_part_for_item = item['value']
                            # 4. Fallback: extract values from the dict itself
                            else:
                                nested_values = [str(v) for v in item.values() if v is not None]
                                extracted_part_for_item = ", ".join(nested_values) if nested_values else str(item)
                        else: # Not a dict, directly use the item
                            extracted_part_for_item = item

                        if extracted_part_for_item is not None:
                            extracted_item_strings.append(str(extracted_part_for_item))

                    final_output_value = ", ".join(extracted_item_strings)

                    # If after processing the list, it's still empty, use string representation of raw_answer
                    if not final_output_value: # Catches "" if extracted_item_strings was empty
                        final_output_value = str(raw_answer) # e.g., if raw_answer was [], becomes "[]"

                else: # raw_answer is not a list (e.g., string, int, dict directly)
                    final_output_value = str(raw_answer)
            else: # No 'answer' key in value_dict
                final_output_value = '--' # User requested default if 'answer' key is missing

            # Final check for any remaining empty/None values, including '[]' and '{}' string representations
            if final_output_value is None or final_output_value == '' or final_output_value == 'None' or final_output_value == '[]' or final_output_value == '{}':
                final_output_value = '--'

            d[key] = final_output_value

        return d
    
    except Exception as e:
        with open('dataT-answer-onresponse.json', "w", encoding="utf-8") as f:
            json.dump(dffT, f, indent=4, ensure_ascii=False)
        return {'Err': str(e)}

# getlistdata buat ambil semua list di survey itu, kalo ini search by id
def getdataReview(namafile='data_survey.json'):
    '''Function untuk mengambil data permukaan aja, tanpa get isian dalemnya, sama kayak __get_list_data tpi search by id'''
    # Open the file and load its content
    with open(namafile, 'r') as file:
        df = json.load(file)
        # df = json.dumps(file)
    try:
        dff = json.loads(df['data'])
    except TypeError:
        dff = df['data']
    # remove unwanted key
    # rmkey = ['region','region_metadata','pre_defined_data','data']
    # for key in rmkey:
    #     dff.pop(key, None)
    try:
        listcol = ['_id','id', 'survey_period_id', 'mode','code_identity', 'assignment_status_id', 'assignment_status_alias', 
            'data1', 'data2', 'data3', 'data4', 'data5', 'data6', 'data7', 'data8', 'data9', 'data10', 
            'date_created','date_modified', 'is_active', 'current_user_username','current_user_survey_role_name','locked_by_user', 'locked_by_another',
            'email','latitude','longitude','pending_upload_assignment_id']
        dff = {k: dff[k] for k in listcol if k in dff}
    except:
        dff = None
    return dff

def getdataPES(namafile='data_survey.json'):
    '''FUNCTION FOR GETTING DATA PES'''
    # Open the file and load its content
    with open(namafile, 'r') as file:
        df = json.load(file)
    dff = json.loads(df['data']['data'])['answers']
    dffT = {item["dataKey"]: item for item in dff}

    ids4 = ['number_group_member', 'currency_spending', 'details_spending', 'var_spending', 'local_package_tour_spending', 'accommodation_spending', 'food_spending', 'domestic_flight_spending', 'local_transport_bus', 'local_transport_train', 'local_transport_water_transport', 'other_local_transportation_spending', 'vehicle_rent_spending', 'shopping_spending', 'entertainment_spending', 'health_spending', 'training_spending', 'charity_spending', 'others_spending', ]
    # init a dict for data
    col_list = \
        [f"r{i}" for i in range(1,6)] + \
        ["r5b"] + [f"r{i}" for i in range(6,9)] + ["r9ab","r9ac"] + \
        [f"r9b{j}" for j in range(1,6)] + [f"r9b{j}c" for j in range(1,6)] + \
        [f"r10.{j}.1" for j in range(1,14)] + \
        [f"r10.{j}.2" for j in range(1,14)] + \
        [f"r11.{j}" for j in range(1,5)] + ['r12'] + ids4 + \
        [f"r{i}" for i in range(14,18)] + \
        [f"r18a_{k}" for k in ['arrival','departure']] + [f"r18b_{k}" for k in ['arrival','departure']] + [f"r18c_{k}" for k in ['arrival','departure']] + \
        [f"r19_{j}" for j in range(1,15)] +\
        [f"r{i}" for i in range(20,27)]
    d = dict.fromkeys(col_list, '--')

    d['r1'] = dffT['name']['answer'] if 'name' in dffT else '--'
    d['r2'] = dffT['age']['answer'] if 'age' in dffT else '--'
    d['r3'] = dffT['sex']['answer'][0]['value'] if 'sex' in dffT and dffT['sex'].get('answer') else '--'
    d['r4'] = dffT['nationality']['answer'][0]['label'] if 'nationality' in dffT and dffT['nationality'].get('answer') else '--'
    d['r5'] = dffT['country_residence']['answer'][0]['label'] if 'country_residence' in dffT and dffT['country_residence'].get('answer') else '--'
    d['r5b'] = dffT['city_residence']['answer'][0]['label'] if 'city_residence' in dffT and dffT['city_residence'].get('answer') else '--'
    d['r6'] = dffT['main_purpose']['answer'][0]['value'] if 'main_purpose' in dffT and dffT['main_purpose'].get('answer') else '--'

    # BLOK2
    d['r7'] = dffT['port_entry']['answer'][0]['label'] if 'port_entry' in dffT and dffT['port_entry'].get('answer') else '--'
    d['r8'] = dffT['length_of_stay']['answer'] if 'length_of_stay' in dffT else '--'

    # main dest
    main_dest_kab_key = 'main_destination_kab'
    d['r9ab'] = dffT[main_dest_kab_key]['answer'][0]['label'] if main_dest_kab_key in dffT and dffT[main_dest_kab_key].get('answer') else '--'
    len_stay_main_dest_key = 'len_stay_main_dest'
    d['r9ac'] = dffT[len_stay_main_dest_key]['answer'] if len_stay_main_dest_key in dffT else '--'

    # other dest
    for i in range(1, 6):
        prov_key = f"other_destination_prov_{i}"
        # Check if the key exists and has a non-empty 'answer' list before attempting to access
        if prov_key not in dffT or not dffT[prov_key].get('answer'):
            continue

        # a = dffT[prov_key]['answer'][0]['label']
        # Keeping the original logic for skipping if label is default/empty, though direct `dffT` access might reduce this need
        # if a in ["", "Select an option", "Pilih salah satu"]:
        #    continue
        kab_key = f"other_destination_kab_{i}"
        d[f"r9b{i}"] = dffT[kab_key]['answer'][0]['label'] if kab_key in dffT and dffT[kab_key].get('answer') else '--'

        len_key = f"len_stay_other_dest_{i}"
        d[f"r9b{i}c"] = dffT[len_key]['answer'] if len_key in dffT else '--'

    # BLOK3
    for i in range(1,14):
        key_attr = f"tourism_attraction_{i:02}"
        d[f"r10.{i}.1"] = dffT[key_attr]['answer'][0]['value'] if key_attr in dffT and dffT[key_attr].get('answer') else '--'
        # jika ada terpilih
        if d[f"r10.{i}.1"] == '1':
            key_len = f"len_stay_tourism_{i}"
            d[f"r10.{i}.2"] = dffT[key_len]['answer'] if key_len in dffT else '--'

    #BLOK4
    # tidak semua datanya diambil sih
    for i in range(1,5):
        key_accom = f"accommodation_{i:02}"
        d[f"r11.{i}"] = dffT[key_accom]['answer'][0]['value'] if key_accom in dffT and dffT[key_accom].get('answer') else '--'
    use_tour_package_key = 'use_tour_package'
    d[f"r12"] = dffT[use_tour_package_key]['answer'][0]['value'] if use_tour_package_key in dffT and dffT[use_tour_package_key].get('answer') else '--'

    #BLOK5
    ids4 = ['number_group_member', 'currency_spending', 'details_spending', 'var_spending', 'local_package_tour_spending', 'accommodation_spending', 'food_spending', 'domestic_flight_spending', 'local_transport_bus', 'local_transport_train', 'local_transport_water_transport', 'other_local_transportation_spending', 'vehicle_rent_spending', 'shopping_spending', 'entertainment_spending', 'health_spending', 'training_spending', 'charity_spending', 'others_spending', ]
    for id4 in ids4:
        if id4 in dffT: # Check if id4 exists in dffT
            if id4 == 'currency_spending':
                d[id4] = dffT[id4]['answer'][0]['label'] if dffT[id4].get('answer') else '--'
            elif id4 == 'var_spending':
                d[id4] = int(dffT[id4]['answer'].replace(',','')) if dffT[id4].get('answer') else '--'
            else:
                d[id4] = dffT[id4]['answer']
        else:
            d[id4] = '--' # Assign '--' if key not found in dffT

    #BLOK6
    main_occupation_key = 'main_occupation'
    d['r14'] = dffT[main_occupation_key]['answer'][0]['value'] if main_occupation_key in dffT and dffT[main_occupation_key].get('answer') else '--'
    # r15 skip (original comment)
    freq_visit_key = 'freq_visit'
    d['r16'] = dffT[freq_visit_key]['answer'] if freq_visit_key in dffT else '--'
    #
    for i in ['arrival', 'departure']:
        key_airline = f'airline_{i}'
        d[f'r18a_{i}'] = dffT[key_airline]['answer'][0]['label'] if key_airline in dffT and dffT[key_airline].get('answer') else '--'

        key_currency = f'currency_{i}'
        d[f'r18b_{i}'] = dffT[key_currency]['answer'][0]['label'] if key_currency in dffT and dffT[key_currency].get('answer') else '--'

        key_value = f'value_{i}'
        d[f'r18c_{i}'] = dffT[key_value]['answer'] if key_value in dffT else '--'

    #BLOK7
    for i in range(1,15):
        key_activities = f'activities_{i:02}'
        d[f'r19_{i}'] = dffT[key_activities]['answer'][0]['value'] if key_activities in dffT and dffT[key_activities].get('answer') else '--'
        #d[f'r19_{i}'] = page.locator(f"//div[@id='activities_{i:02}']//input[@type='checkbox']").is_selected() # Original commented out

    wonderful_indonesia_key = 'wonderful_indonesia'
    d['r20'] = dffT[wonderful_indonesia_key]['answer'][0]['value'] if wonderful_indonesia_key in dffT and dffT[wonderful_indonesia_key].get('answer') else '--'
    ecofriendly_principle_key = 'ecofriendly_principle'
    d['r21'] = dffT[ecofriendly_principle_key]['answer'][0]['value'] if ecofriendly_principle_key in dffT and dffT[ecofriendly_principle_key].get('answer') else '--'
    satisfaction_lvl_key = 'satisfaction_lvl'
    d['r22'] = dffT[satisfaction_lvl_key]['answer'][0]['value'] if satisfaction_lvl_key in dffT and dffT[satisfaction_lvl_key].get('answer') else '--'
    intention_to_visit_key = 'intention_to_visit'
    d['r23'] = dffT[intention_to_visit_key]['answer'][0]['value'] if intention_to_visit_key in dffT and dffT[intention_to_visit_key].get('answer') else '--'

    #BLOK8
    note_key = 'note'
    d['r24'] = dffT[note_key]['answer'] if note_key in dffT else '--'
    impression_key = 'impression'
    d['r25'] = dffT[impression_key]['answer'] if impression_key in dffT else '--'
    viplounge_key = 'viplounge'
    d['r26'] = dffT[viplounge_key]['answer'][0]['value'] if viplounge_key in dffT and dffT[viplounge_key].get('answer') else '--'

    # FINISH
    return d
