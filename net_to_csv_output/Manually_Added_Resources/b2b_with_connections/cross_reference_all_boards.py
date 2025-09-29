#!/usr/bin/env python3
# crossref_all_folder.py
#
# Cross-reference ALL nets across every CSV in the same folder as this script.
# Outputs -> ./output:
#   - Board_To_Board_Connector_Revision_Cross_Reference.csv
#   - Cross_Reference_By_Label.csv
#   - Board_To_Board_Connector_Conflicts.csv
#   - Net_Label_Conflicts.csv
#   - cross_reference.xlsx with sheets:
#       B2B_Connector_Cross_Ref, Net_Label_Cross_Ref,
#       B2B_Connector_Conflicts, Net_Label_Conflicts
#
# Notes:
# - No special text formatting; blanks remain blanks (no 'nan' strings).
# - Keeps conflict highlighting in both summary sheets AND the large matrix sheets.
# - Net_Label_Conflicts uses OR logic for highlighting.

import sys, re
import pandas as pd
from pathlib import Path

REQUIRED = ["Schematic Node Name", "Schematic Node Pin", "Label", "Device", "Net ID Pin"]

# -------- helpers --------
def clean_pin_token(s: str) -> str:
    s = str(s).strip()
    if s == "" or s.lower() == "nan":
        return ""
    m = re.fullmatch(r"(\d+)\.0+", s)
    return m.group(1) if m else s

def load_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} missing columns: {missing}")
    # Normalize strings
    for c in REQUIRED:
        df[c] = df[c].astype(str).str.strip().replace({"nan": ""})
    # Clean float-like pins to plain integer strings
    df["Schematic Node Pin"] = df["Schematic Node Pin"].apply(clean_pin_token)
    df["Net ID Pin"]         = df["Net ID Pin"].apply(clean_pin_token)
    # Derived fields
    df["Connector"] = df["Schematic Node Name"].str.extract(r"^(J[12])")[0].fillna("")
    df["Pin"]       = df["Schematic Node Pin"]
    df["Board"]     = path.stem
    # Rename for consistency
    df = df.rename(columns={"Schematic Node Name":"Node","Schematic Node Pin":"Node Pin"})
    return df[["Board","Node","Node Pin","Connector","Pin","Label","Device","Net ID Pin"]]

def pivot_first_nonblank(df, idx, col, val):
    return df.pivot_table(
        index=idx, columns=col, values=val,
        aggfunc=lambda x: next((v for v in x if isinstance(v, str) and v.strip() != ""), "")
    )

def pivot_concat_unique(df, idx, col, val):
    return df.pivot_table(
        index=idx, columns=col, values=val,
        aggfunc=lambda x: "; ".join(sorted(set([v for v in x if isinstance(v, str) and v.strip() != ""])))
    )

def add_suffix(d, s):
    d2 = d.copy()
    d2.columns = [f"{c} | {s}" for c in d2.columns]
    return d2

def excel_col_letter(idx0):
    # 0-based index -> Excel column letters
    s = ""
    n = idx0
    while True:
        n, rem = divmod(n, 26)
        s = chr(65 + rem) + s
        if n == 0:
            break
        n -= 1
    return s

# -------- main --------
def main() -> int:
    script_dir = Path(__file__).parent.resolve()
    out_dir = script_dir / "output"
    out_dir.mkdir(exist_ok=True)

    csvs = sorted(p for p in script_dir.glob("*.csv"))
    if not csvs:
        print("No CSVs found."); return 0

    parts = []
    for p in csvs:
        try:
            df = load_csv(p); parts.append(df)
            print(f"Loaded {p.name}: {len(df)} rows")
        except Exception as e:
            print(f"Skipping {p.name}: {e}")
    if not parts:
        print("No valid CSVs loaded."); return 0

    all_df = pd.concat(parts, ignore_index=True)

    # ---------- WIDE by connector (J1/J2) ----------
    conn_df = all_df[all_df["Connector"] != ""].copy()
    if conn_df.empty:
        wide_by_connector = pd.DataFrame(columns=["Connector","Pin"])
    else:
        w_label  = pivot_first_nonblank(conn_df, ["Connector","Pin"], "Board", "Label")
        w_device = pivot_first_nonblank(conn_df, ["Connector","Pin"], "Board", "Device")
        w_netid  = pivot_first_nonblank(conn_df, ["Connector","Pin"], "Board", "Net ID Pin")
        wide_by_connector = (
            add_suffix(w_label, "Label")
            .join(add_suffix(w_device, "Device"))
            .join(add_suffix(w_netid, "Net ID Pin"))
            .reset_index()
            .sort_values(by=["Connector","Pin"], key=lambda s: s if s.name!="Pin" else s.map(lambda v:(len(v), v)))
        ).fillna("")

    # ---------- WIDE by label (ALL nets) ----------
    w_node    = pivot_concat_unique(all_df, ["Label"], "Board", "Node")
    w_nodepin = pivot_concat_unique(all_df, ["Label"], "Board", "Node Pin")
    w_device2 = pivot_first_nonblank(all_df, ["Label"], "Board", "Device")
    w_netid2  = pivot_first_nonblank(all_df, ["Label"], "Board", "Net ID Pin")

    wide_by_label = (
        add_suffix(w_device2, "Device")
        .join(add_suffix(w_netid2, "Net ID Pin"))
        .join(add_suffix(w_node, "Node"))
        .join(add_suffix(w_nodepin, "Node Pin"))
        .reset_index()
        .sort_values(by=["Label"])
    ).fillna("")

    # reorder Cross_Reference_By_Label columns: Label, all Device cols, then Net ID Pin, Node, Node Pin
    boards = sorted(set(all_df["Board"]))
    ordered = ["Label"]
    ordered += [f"{b} | Device"     for b in boards if f"{b} | Device"     in wide_by_label.columns]
    ordered += [f"{b} | Net ID Pin" for b in boards if f"{b} | Net ID Pin" in wide_by_label.columns]
    ordered += [f"{b} | Node"       for b in boards if f"{b} | Node"       in wide_by_label.columns]
    ordered += [f"{b} | Node Pin"   for b in boards if f"{b} | Node Pin"   in wide_by_label.columns]
    wide_by_label = wide_by_label.reindex(columns=ordered)

    # ---------- Conflicts: Board_To_Board_Connector_Conflicts ----------
    if not wide_by_connector.empty:
        bset = sorted({c.split(" | ")[0] for c in wide_by_connector.columns if " | " in c})
        rows=[]
        for _, r in wide_by_connector.iterrows():
            def vals(suf):
                out={}
                for b in bset:
                    col = f"{b} | {suf}"
                    v = r.get(col, "")
                    if pd.isna(v): continue
                    v = str(v).strip()
                    if v != "":
                        out[b] = v
                return out
            vL, vD, vN = vals("Label"), vals("Device"), vals("Net ID Pin")
            rows.append({
                "Connector": r["Connector"], "Pin": r["Pin"],
                "Label conflict": len(set(vL.values())) > 1,
                "Device conflict": len(set(vD.values())) > 1,
                "Net ID Pin conflict": len(set(vN.values())) > 1,
                "Files With Conflicts": "; ".join(sorted(
                    set(vL.keys() if len(set(vL.values())) > 1 else [])
                    | set(vD.keys() if len(set(vD.values())) > 1 else [])
                    | set(vN.keys() if len(set(vN.values())) > 1 else [])
                )),
                "Label unique": "; ".join(sorted(set(vL.values()))),
                "Device unique": "; ".join(sorted(set(vD.values()))),
                "Device present": len(vD),
                "Net ID Pin present": len(vN),
                "Net ID Pin unique": "; ".join(sorted(set(vN.values()))),
            })
        conn_conflicts = pd.DataFrame(rows, columns=[
            "Connector","Pin",
            "Label conflict","Device conflict","Net ID Pin conflict",
            "Files With Conflicts",
            "Label unique","Device unique","Device present","Net ID Pin present","Net ID Pin unique",
        ]).fillna("")
    else:
        conn_conflicts = pd.DataFrame(columns=[
            "Connector","Pin",
            "Label conflict","Device conflict","Net ID Pin conflict",
            "Files With Conflicts",
            "Label unique","Device unique","Device present","Net ID Pin present","Net ID Pin unique",
        ])

    # ---------- Conflicts: Net_Label_Conflicts ----------
    rows=[]
    for _, r in wide_by_label.iterrows():
        def getvals(suf):
            out={}
            for b in boards:
                col = f"{b} | {suf}"
                v = r.get(col, "")
                if pd.isna(v): continue
                v = str(v).strip()
                if v != "":
                    out[b] = v
            return out
        vD, vN, vNode, vNodePin = getvals("Device"), getvals("Net ID Pin"), getvals("Node"), getvals("Node Pin")
        dev_conf = len(set(vD.values())) > 1
        net_conf = len(set(vN.values())) > 1
        rows.append({
            "Label": r["Label"],
            "Net ID Pin conflict": net_conf,
            "Device conflict": dev_conf,
            "Files With Conflicts": "; ".join(sorted(
                set(vD.keys() if dev_conf else []) |
                set(vN.keys() if net_conf else []) |
                set(vNode.keys() if len(set(vNode.values())) > 1 else []) |
                set(vNodePin.keys() if len(set(vNodePin.values())) > 1 else [])
            )),
            "Device unique": "; ".join(sorted(set(vD.values()))),
            "Device present": len(vD),
            "Net ID Pin unique": "; ".join(sorted(set(vN.values()))),
            "Net ID Pin present": len(vN),
            "Node unique": "; ".join(sorted(set(vNode.values()))),
            "Node conflict": len(set(vNode.values())) > 1,
            "Node Pin conflict": len(set(vNodePin.values())) > 1,
            "Node present": len(vNode),
            "Node Pin unique": "; ".join(sorted(set(vNodePin.values()))),
            "Node Pin present": len(vNodePin),
        })
    label_conflicts = pd.DataFrame(rows, columns=[
        "Label",
        "Net ID Pin conflict","Device conflict",
        "Files With Conflicts",
        "Device unique","Device present",
        "Net ID Pin unique","Net ID Pin present",
        "Node unique","Node conflict","Node Pin conflict","Node present","Node Pin unique","Node Pin present",
    ]).fillna("")

    # ---------- Write CSVs ----------
    out_conn_wide = out_dir / "Board_To_Board_Connector_Revision_Cross_Reference.csv"
    out_label_wide = out_dir / "Cross_Reference_By_Label.csv"
    out_conn_conf = out_dir / "Board_To_Board_Connector_Conflicts.csv"
    out_label_conf = out_dir / "Net_Label_Conflicts.csv"

    wide_by_connector.to_csv(out_conn_wide, index=False)
    wide_by_label.to_csv(out_label_wide, index=False)
    conn_conflicts.to_csv(out_conn_conf, index=False)
    label_conflicts.to_csv(out_label_conf, index=False)

    # ---------- Write Excel with highlighting ----------
    xlsx_path = out_dir / "Cross_Reference.xlsx"
    with pd.ExcelWriter(xlsx_path, engine="xlsxwriter") as writer:
        wide_by_connector.to_excel(writer, sheet_name="B2B_Connector_Cross_Ref", index=False)
        wide_by_label.to_excel(writer, sheet_name="Net_Label_Cross_Ref", index=False)
        conn_conflicts.to_excel(writer, sheet_name="B2B_Connector_Conflicts", index=False)
        label_conflicts.to_excel(writer, sheet_name="Net_Label_Conflicts", index=False)

        wb = writer.book
        red = wb.add_format({"bg_color": "#FFC7CE"})

        # Summary: B2B_Connector_Conflicts (each conflict cell turns red if TRUE)
        ws_cc = writer.sheets["B2B_Connector_Conflicts"]
        nrows_cc = len(conn_conflicts) + 1
        ws_cc.conditional_format(f"C2:C{nrows_cc}", {"type":"cell","criteria":"==","value":True, "format":red})
        ws_cc.conditional_format(f"D2:D{nrows_cc}", {"type":"cell","criteria":"==","value":True, "format":red})
        ws_cc.conditional_format(f"E2:E{nrows_cc}", {"type":"cell","criteria":"==","value":True, "format":red})

        # Summary: Net_Label_Conflicts
        ws_lc = writer.sheets["Net_Label_Conflicts"]
        nrows_lc = len(label_conflicts) + 1
        # Label goes red if EITHER conflict is TRUE (OR)
        ws_lc.conditional_format(f"A2:A{nrows_lc}", {
            "type":"formula", "criteria":"=OR($B2=TRUE,$C2=TRUE)", "format":red
        })
        # Each conflict cell goes red when that cell is TRUE
        ws_lc.conditional_format(f"B2:B{nrows_lc}", {"type":"cell","criteria":"==","value":True, "format":red})
        ws_lc.conditional_format(f"C2:C{nrows_lc}", {"type":"cell","criteria":"==","value":True, "format":red})

        # Matrix highlighting helpers
        def highlight_conflicts_matrix(ws, df, group_suffixes):
            df2 = df.fillna("")
            groups = { suf: [i for i,c in enumerate(df2.columns) if c.endswith(f" | {suf}")]
                       for suf in group_suffixes }
            for r in range(len(df2)):  # 0-based row in data
                for suf, idxs in groups.items():
                    vals = [str(df2.iat[r, i]).strip() for i in idxs if str(df2.iat[r, i]).strip() != ""]
                    if len(set(vals)) > 1 and idxs:
                        first, last = min(idxs), max(idxs)
                        row1 = r + 2  # + header row
                        c1 = excel_col_letter(first) + str(row1)
                        c2 = excel_col_letter(last)  + str(row1)
                        ws.conditional_format(f"{c1}:{c2}", {"type":"no_blanks", "format":red})

        ws_conn = writer.sheets["B2B_Connector_Cross_Ref"]
        ws_lab  = writer.sheets["Net_Label_Cross_Ref"]
        if not wide_by_connector.empty:
            highlight_conflicts_matrix(ws_conn, wide_by_connector, ["Label","Device","Net ID Pin"])
        if not wide_by_label.empty:
            highlight_conflicts_matrix(ws_lab,  wide_by_label,  ["Device","Net ID Pin"])

        # Freeze first row and first column on every sheet
        for sheet_name in [
            "B2B_Connector_Cross_Ref",
            "Net_Label_Cross_Ref",
            "B2B_Connector_Conflicts",
            "Net_Label_Conflicts",
        ]:
            writer.sheets[sheet_name].freeze_panes(1, 1)  # top row + first column


    print("Wrote:")
    print(f"  {out_conn_wide.name}")
    print(f"  {out_label_wide.name}")
    print(f"  {out_conn_conf.name}")
    print(f"  {out_label_conf.name}")
    print(f"  {xlsx_path.name}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
