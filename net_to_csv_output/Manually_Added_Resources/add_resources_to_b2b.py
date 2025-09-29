#!/usr/bin/env python3
"""
add_sys_resource_to_b2b_conn.py

Populate Device and Net ID Pin on J1/J2 (board-to-board) rows by looking up exact
Label matches elsewhere in the SAME CSV where both Device and Net ID Pin are present.

Behavior:
- Finds all CSV files in the same directory as this script (non-recursive).
- For each CSV, enriches Device and Net ID Pin on J1/J2 rows only if blank.
- Writes results to a "b2b_with_connections" subfolder alongside the script.
- Output filenames are identical to input filenames.
- Original files are not modified.

Notes:
- Matching is EXACT on the "Label" column.
"""

import sys
from pathlib import Path
import pandas as pd

REQUIRED_COLS = ["Schematic Node Name", "Schematic Node Pin", "Label", "Device", "Net ID Pin"]

def load_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing required columns: {missing}")
    for col in REQUIRED_COLS:
        df[col] = df[col].astype(str).str.strip().replace({"nan": ""})
    return df

def label_mapping(df: pd.DataFrame) -> pd.DataFrame:
    has_both = (df["Device"] != "") & (df["Net ID Pin"] != "") & (df["Label"] != "")
    mapping = (
        df.loc[has_both, ["Label", "Device", "Net ID Pin"]]
          .drop_duplicates()
          .groupby("Label", as_index=True)
          .agg({"Device": "first", "Net ID Pin": "first"})
    )
    return mapping

def enrich_df(df: pd.DataFrame) -> pd.DataFrame:
    m = label_mapping(df)
    is_j = df["Schematic Node Name"].str.match(r"^J[12]\b", na=False)

    out = df.copy()
    target_idx = out.index[is_j & ((out["Device"] == "") | (out["Net ID Pin"] == ""))]

    updated = 0
    for i in target_idx:
        label = out.at[i, "Label"]
        if label in m.index:
            dev = m.at[label, "Device"]
            net = m.at[label, "Net ID Pin"]
            if out.at[i, "Device"] == "":
                out.at[i, "Device"] = dev
            if out.at[i, "Net ID Pin"] == "":
                out.at[i, "Net ID Pin"] = net
            updated += 1

    print(f"{updated} J1/J2 rows enriched out of {is_j.sum()} J1/J2 rows in this file.")
    return out

def main():
    script_dir = Path(__file__).parent.resolve()
    out_dir = script_dir / "b2b_with_connections"
    out_dir.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(script_dir.glob("*.csv"))
    if not csv_files:
        print("No CSV files found in the script directory.")
        sys.exit(0)

    exit_code = 0
    for in_path in csv_files:
        try:
            df = load_csv(in_path)
            enriched = enrich_df(df)
            out_path = out_dir / in_path.name
            enriched.to_csv(out_path, index=False)
            print(f"Wrote: {out_path}")
        except Exception as e:
            print(f"ERROR processing {in_path}: {e}", file=sys.stderr)
            exit_code = 1

    sys.exit(exit_code)

if __name__ == "__main__":
    main()
