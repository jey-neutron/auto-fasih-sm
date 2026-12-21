PLUGIN_VERSION = 'v1.0.2'

# from __future__ import annotations
from core import __check_stop, __get_playwright_page   # ambil dari core kalau perlu

import ast
import json
from pathlib import Path
from typing import Any

import gspread
import pandas as pd
from google.oauth2.service_account import Credentials
from gspread.utils import rowcol_to_a1

CREDS_FILE = 'service_account_autof.json'


def _base_dir() -> Path:
    """Sama seperti seedata: relatif ke CWD (root)."""
    return Path.cwd()


def _parse_entry(var_input_entry: Any) -> list[str]:
    if var_input_entry is None:
        return []
    if isinstance(var_input_entry, (list, tuple)):
        return [str(x).strip() for x in var_input_entry if str(x).strip()]
    raw = str(var_input_entry).strip()
    if not raw:
        return []
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(raw)
            if isinstance(parsed, (list, tuple)):
                return [str(x).strip() for x in parsed if str(x).strip()]
            if isinstance(parsed, str) and parsed.strip():
                return [parsed.strip()]
        except Exception:
            continue
    return [p.strip() for line in raw.splitlines() for p in line.split(",") if p.strip()]


def _load_df(path: Path, instance: Any) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str, sep=instance.pilsep.get())
    elif ext in {".xlsx", ".xls"}:
        df = pd.read_excel(path, engine="openpyxl")
    else:
        raise ValueError(f"Format tidak didukung: {ext}")
    df.columns = [str(c).replace("\ufeff", "").strip() for c in df.columns]
    df = df.fillna("")
    for col in df.select_dtypes(include=["datetime64[ns]", "datetimetz"]).columns:
        df[col] = df[col].astype(str)
    instance.log_message(f"Baca {path.name}: {len(df)} baris.")
    return df


def _split_mode(entry: Any) -> tuple[str, Any]:
    """Pisahkan mode (col/row) dari var_input_entry. Default: col."""
    if isinstance(entry, dict):
        return str(entry.get("mode", "col")).strip().lower(), entry.get("files", [])
    if isinstance(entry, str):
        head, sep, rest = entry.partition(":")
        if sep and head.strip().lower() in ("col", "row"):
            return head.strip().lower(), rest
    return "col", entry


def _unique_names(names: list[str]) -> list[str]:
    """Nama sama dibedakan: a.csv, a (1).csv, a (2).csv"""
    seen: dict[str, int] = {}
    out: list[str] = []
    for n in names:
        c = seen.get(n, 0)
        seen[n] = c + 1
        if c == 0:
            out.append(n)
        else:
            p = Path(n)
            out.append(f"{p.stem} ({c}){p.suffix}")
    return out


def merge_csv_files(instance: Any, var_input_entry: Any) -> Path | None:
    """Merge CSV. var_input_entry: 'col:a.csv,b.csv' | 'row:a.csv,b.csv' | dict | tanpa mode = col."""
    GAP_COLS = 1

    mode, raw_files = _split_mode(var_input_entry)
    if mode not in ("col", "row"):
        instance.log_message(f"ERROR: mode tidak valid: {mode} (pakai col/row).", 'red_tag')
        return None

    base_dir = _base_dir()
    files = _parse_entry(raw_files)
    if not files:
        instance.log_message("ERROR: var_input_entry kosong.", 'red_tag')
        return None

    labels = _unique_names([Path(f).name for f in files])

    dfs: list[pd.DataFrame] = []
    for name in files:
        p = base_dir / name
        if not p.exists():
            instance.log_message(f"ERROR: File tidak ada: {p}", 'red_tag')
            return None
        dfs.append(_load_df(p, instance).reset_index(drop=True))

    if mode == "col":
        blocks: list[pd.DataFrame] = []
        for i, (df, label) in enumerate(zip(dfs, labels)):
            df.insert(0, label, label)
            blocks.append(df)
            if GAP_COLS > 0 and i < len(dfs) - 1:
                for g in range(GAP_COLS):
                    blocks.append(pd.DataFrame({f"gap_{i+1}_{g+1}": [""] * len(df)}))
        merged = pd.concat(blocks, axis=1).fillna("")
    else:
        def _norm(cols: list) -> list[str]:
            return [str(c).strip().lower() for c in cols]

        base_cols = list(dfs[0].columns)
        base_norm = _norm(base_cols)

        for label, df in zip(labels, dfs):
            instance.log_message(f"Kolom {label} ({len(df.columns)}): {list(df.columns)}")

        for i in range(1, len(dfs)):
            label, df = labels[i], dfs[i]
            cols = list(df.columns)
            cn = _norm(cols)
            if cn == base_norm:
                df.columns = base_cols
            elif len(cn) == len(base_norm) and sorted(cn) == sorted(base_norm) and len(set(cn)) == len(cn):
                df.columns = cn
                df = df[base_norm]
                df.columns = base_cols
                dfs[i] = df
                instance.log_message(f"WARNING: Urutan kolom {label} beda, disesuaikan ke file pertama.", 'orange_tag')
            elif len(cols) == len(base_cols):
                df.columns = base_cols
                instance.log_message(
                    f"WARNING: Header {label} beda, dipaksa pakai header file pertama (jumlah kolom sama: {len(cols)}). "
                    f"Asli: {cols}", 'orange_tag')
            else:
                missing = [c for c in base_cols if c.strip().lower() not in cn]
                extra = [c for c in cols if c.strip().lower() not in base_norm]
                instance.log_message(
                    f"ERROR: Jumlah kolom {label} ({len(cols)}) != {len(base_cols)}. "
                    f"Kurang: {missing} | Lebih: {extra}", 'red_tag')
                return None

        for label, df in zip(labels, dfs):
            df.insert(0, "file_name", label)
        merged = pd.concat(dfs, axis=0, ignore_index=True).fillna("")

    out_path = base_dir / f"data_merged_{mode}.csv"
    merged.to_csv(out_path, index=False)
    instance.log_message(f"Merge {mode} selesai -> {out_path.name} ({len(merged)} baris).", 'green_tag')
    instance.isdone = 1
    return out_path


def sync_file_to_gsheet(
    instance: Any,
    var_input_entry: Any
) -> None:
    """
    Replace GSheet dari CSV/XLSX lokal (di root/CWD).
    var_input_entry: '[sheet, cell, spreadsheet_id*, creds_file, include_header]' (opsional/parsial).
    """
    filename = instance.filename_entry.get()
    default_sheet = 'data.csv'
    default_cell = 'B2'
    creds_file = CREDS_FILE
    spreadsheet_id = None
    include_header = True

    base_dir = _base_dir()
    file_path = base_dir / filename
    if not file_path.exists():
        instance.log_message(f"ERROR: File tidak ada: {file_path}", 'red_tag')
        return

    toks = _parse_entry(var_input_entry)
    sheet_name = toks[0] if len(toks) >= 1 else default_sheet
    start_cell = toks[1] if len(toks) >= 2 else default_cell
    sheet_id = toks[2] if len(toks) >= 3 else spreadsheet_id
    creds_rel = toks[3] if len(toks) >= 4 else creds_file
    if len(toks) >= 5:
        include_header = toks[4].lower() in {"1", "true", "yes", "y", "ya"}

    if not sheet_id:
        instance.log_message("ERROR: spreadsheet_id kosong.", 'red_tag')
        return

    creds_path = Path(creds_rel) if Path(creds_rel).is_absolute() else base_dir / creds_rel

    try:
        df = _load_df(file_path, instance)
        payload = ([df.columns.tolist()] if include_header else []) + df.values.tolist()

        creds = Credentials.from_service_account_file(
            str(creds_path), scopes=["https://www.googleapis.com/auth/spreadsheets"]
        )
        ws = gspread.authorize(creds).open_by_key(sheet_id).worksheet(sheet_name)

        clear_range = f"{start_cell}:{rowcol_to_a1(max(ws.row_count, 2), max(ws.col_count, 2))}"
        ws.batch_clear([clear_range])
        if payload:
            ws.update(values=payload, range_name=start_cell, value_input_option="RAW")

        instance.log_message(f"Sync selesai -> {sheet_name}!{start_cell} ({len(df)} baris).", 'green_tag')
        instance.isdone = 1
    except Exception as exc:
        instance.log_message(f"ERROR sync: {exc}", 'red_tag')