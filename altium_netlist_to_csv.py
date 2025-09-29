#!/usr/bin/env python3
import sys, re, csv, os
from typing import Dict, List, Tuple, Iterable, Optional, Pattern

def decode_net_name(raw: str) -> str:
    name = raw.replace("\\", "")
    if name.endswith("$"):
        name = name[:-1]
    name = re.sub(r"\s+", " ", name).strip()
    # Remove a single leading '+' so Excel doesn't interpret as a formula
    if name.startswith("+"):
        name = name[1:]
    return name

def parse_netlist(text: str) -> Dict[str, Dict[int, str]]:
    lines = text.splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip().upper().startswith("NET LIST"))
    except StopIteration:
        raise ValueError("NET LIST section not found")
    i = start + 1
    mapping: Dict[str, Dict[int, str]] = {}
    current_net: Optional[str] = None

    while i < len(lines):
        ln = lines[i].rstrip("\n")
        if ln.strip() == "EOS":
            break
        m = re.match(r"\s*NODENAME\s+(.+?)\s*\$\s*$", ln)
        if m:
            current_net = decode_net_name(m.group(1))
            i += 1
            continue

        if current_net is not None and ln.strip():
            tokens = ln.split()
            for j in range(0, len(tokens) - 1, 2):
                refdes = tokens[j]
                pin_s = tokens[j + 1]
                try:
                    pin = int(pin_s)
                except ValueError:
                    continue
                mapping.setdefault(refdes, {})
                mapping[refdes][pin] = current_net
        i += 1
    return mapping

def add_active_low_markers(name: str, active_low_names: Optional[Iterable[str]] = None, heuristic: bool = True) -> str:
    if not name:
        return ""
    base = name
    if active_low_names and base in active_low_names:
        return f"{base}_"
    if heuristic and base.upper().endswith("-CS"):
        return f"{base}_"
    return base

def select_connectors(mapping: Dict[str, Dict[int, str]], connectors: Optional[List[str]], include_regex: Optional[Pattern]) -> List[str]:
    if connectors:
        return [c for c in connectors if c in mapping]
    if include_regex:
        return [ref for ref in mapping.keys() if include_regex.search(ref)]
    default = [r for r in ("J1", "J2") if r in mapping]
    return default if default else sorted(mapping.keys())

def build_rows(mapping: Dict[str, Dict[int, str]], selected: List[str],
               pin_ranges: Optional[Dict[str, Tuple[int, int]]],
               active_low_names: Optional[Iterable[str]], heuristic_active_low: bool) -> List[Tuple[str, int, str]]:
    rows: List[Tuple[str, int, str]] = []
    for ref in selected:
        pins = mapping.get(ref, {})
        if pin_ranges and ref in pin_ranges:
            start, end = pin_ranges[ref]
            for p in range(start, end + 1):
                raw = pins.get(p)
                label = add_active_low_markers(raw, active_low_names, heuristic_active_low) if raw else ""
                rows.append((ref, p, label))
        else:
            for p in sorted(pins.keys()):
                raw = pins[p]
                label = add_active_low_markers(raw, active_low_names, heuristic_active_low)
                rows.append((ref, p, label))

    def ref_key(r: str):
        m = re.search(r"(\d+)$", r)
        return (r if not m else r[:m.start()], int(m.group(1)) if m else -1)

    rows.sort(key=lambda t: (ref_key(t[0]), t[1]))
    return rows

def write_csv(path: str, rows: List[Tuple[str, int, str]]) -> None:
    # Create parent directory only if one is specified
    dirpath = os.path.dirname(path)
    if dirpath:
        os.makedirs(dirpath, exist_ok=True)

    header = ["Schematic Node Name", "Schematic Node Pin", "Label", "Device", "Net ID Pin"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        for node, pin, label in rows:
            # Device and Net ID Pin intentionally left blank for downstream enrichment
            w.writerow([node, pin, label, "", ""])

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Altium netlist -> CSV with required columns")
    parser.add_argument("input", help="Input netlist file (.txt/.net)")
    parser.add_argument("-o", "--output", default="pinmap.csv", help="Output CSV path")
    parser.add_argument("-j", "--connectors", nargs="+", help="Connector designators to include (e.g., J1 J2)")
    parser.add_argument("--include", help="Regex to select connectors (e.g., '^J\\d+$'). Ignored if --connectors given.")
    parser.add_argument("--ranges", nargs="*", help="Optional pin ranges as J:START-END (e.g., J1:1-55 J2:56-110)")
    parser.add_argument("--no-heuristic-active-low", action="store_true")
    parser.add_argument("--active-low", nargs="*", default=[])
    args = parser.parse_args()

    text = open(args.input, "r", encoding="utf-8", errors="ignore").read()
    mapping = parse_netlist(text)

    include_regex = re.compile(args.include) if args.include else None
    selected = select_connectors(mapping, args.connectors, include_regex)

    pin_ranges = None
    if args.ranges:
        pin_ranges = {}
        for item in args.ranges:
            m = re.match(r"^([A-Za-z0-9]+):(\d+)-(\d+)$", item)
            if not m:
                raise SystemExit(f"Bad range spec: {item} (expected J:START-END)")
            ref, s, e = m.group(1), int(m.group(2)), int(m.group(3))
            pin_ranges[ref] = (s, e)

    default_active_low = set([
        "BUS-ACTIVE", "T36-IOX-INTR", "T36-XMIT-RCV",
        "T36-SPI0-CS", "T36-SPI2-CS",
        "T36-STP1-FLAG", "T36-STP1-BUSY", "T36-STP1-STBY"
    ])
    explicit = set(args.active_low) | (default_active_low if not args.no_heuristic_active_low else set())

    rows = build_rows(mapping, selected, pin_ranges, explicit, heuristic_active_low=not args.no_heuristic_active_low)
    write_csv(args.output, rows)
    print(f"Wrote {args.output} with {len(rows)} rows across: {', '.join(selected)}")

if __name__ == "__main__":
    main()
