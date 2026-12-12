"""Transfer KiCad's checked assembly coordinates to OpenSCAD, without re-drawing its outline."""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def interface():
    data = json.loads((ROOT / "kicad/checks/case-interface.json").read_text(encoding="utf-8"))
    digest = sha256((ROOT / "kicad/flower.kicad_pcb").read_bytes()).hexdigest()
    if data["board_sha256"] != digest or data["mm"] != "case XY; +Y rear":
        raise ValueError("Re-export the final KiCad board before building the enclosure")
    return data


def sync():
    data = interface()
    values = {"board_sha": data["board_sha256"], "board_outline": data["outline"]}
    for key in ("tf_size", "tf_center_from_row"):
        values[key] = data[key]
    for ref in ("H1","H2","H3","H4","SW1","J1","J2","J3","J4","J6","J7","J10"):
        values[f"pcb_{ref}"] = data["anchors"][ref]
    for ref in ("J1","J2","J3","J4","J6","J7"):
        values[f"pads_{ref}"] = data["pads"][ref]
    lines = ["// From the checked KiCad board, in shell XY (+Y rear). Run models/export.py."]
    lines.extend(f"{k}={json.dumps(v, separators=(',', ':'))};" for k,v in values.items())
    (ROOT / "models/carrier-interface.scad").write_text("\n".join(lines)+"\n", encoding="utf-8")


if __name__ == "__main__":
    sync()
