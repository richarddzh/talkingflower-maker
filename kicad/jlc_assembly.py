"""Repackage the domestic JLC upload tables without replacing an already uploaded CAM."""
import csv
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def factory_bom(root, parts):
    with (root/"assembly/parts-zh.csv").open(encoding="utf-8-sig", newline="") as src:
        footprints = {r["LCSC Part #"]: r["KiCad封装"] for r in csv.DictReader(src)}
    by_ref = {}
    with (root/"assembly/bom.csv").open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != ["位号","封装","型号","嘉立创元器件编号"]:
            raise ValueError(f"Unexpected domestic BOM header: {reader.fieldnames}")
        for row in reader:
            code = row["嘉立创元器件编号"]
            if code not in footprints or not row["型号"] or not row["封装"]:
                raise ValueError(f"Incomplete catalog match: {row}")
            for ref in row["位号"].split(","):
                if ref in by_ref or ref not in parts or parts[ref].GetFPIDAsString() != footprints[code]:
                    raise ValueError(f"Designator or footprint mismatch: {ref} / {code}")
                # J4's low and standard sockets share the PCB land pattern.
                if ref == "J4" and row["型号"] != parts[ref].GetValue().split(" / ", 1)[0]:
                    raise ValueError(f"J4 socket height/MPN does not match the saved board: {row['型号']}")
                by_ref[ref] = row
    if by_ref.keys() != parts.keys():
        raise ValueError("BOM designators differ from board placements")
    return by_ref


def pack(root, board):
    assembly = root/"assembly"
    parts = {f.GetReference(): f for f in board.GetFootprints() if not f.GetReference().startswith("H")}
    refs = factory_bom(root, parts)
    cpl = assembly/"positions-jlc-review.csv"
    with cpl.open(encoding="utf-8-sig", newline="") as src:
        positions = [r["Designator"] for r in csv.DictReader(src)]
    if len(positions) != len(refs) or set(positions) != refs.keys():
        raise ValueError("CPL designators differ from BOM")
    pcb, cam = root/"flower.kicad_pcb", root/"fabrication/flower-low-cost-pcb.zip"
    if json.loads((root/"checks/case-interface.json").read_bytes())["board_sha256"] != sha256(pcb.read_bytes()).hexdigest():
        raise ValueError("Stale board exports; run export.py before packaging assembly")
    with ZipFile(assembly/"flower-jlc-assembly.zip","w",ZIP_DEFLATED) as z:
        release=[f"{board.GetTitleBlock().GetRevision()}; top-side through-hole assembly only (8 parts, 41 joints).", "SHA-256:"]
        for path in (pcb,cam,assembly/"bom.csv",cpl):
            release.append(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}")
            if path.suffix==".csv":
                z.write(path,path.name)
        release.extend(["", f"J4: {refs['J4']['型号']} / {refs['J4']['嘉立创元器件编号']} (8.5 mm standard).",
                        "Existing orders are NOT updated. Check for older C27985231 (5 mm) before assembly."])
        z.writestr("release.txt","\n".join(release)+"\n")


if __name__ == "__main__":
    import pcbnew
    root = Path(__file__).resolve().parent
    pack(root, pcbnew.LoadBoard(str(root/"flower.kicad_pcb")))
