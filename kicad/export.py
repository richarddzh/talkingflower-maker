"""Export Rev B CAM, placement and previews with KiCad 10's bundled Python."""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
import pcbnew as k

root = Path(__file__).resolve().parent
pcb = root / "flower.kicad_pcb"
board = k.LoadBoard(str(pcb))
cli = os.environ.get("KICAD_CLI", str(Path(sys.executable).with_name("kicad-cli.exe")))


def run(*args):
    subprocess.run([cli, "pcb", *map(str, args), str(pcb)], check=True)


def pins(ref):
    return {p.GetNumber(): p.GetNetname() for p in parts[ref].Pads()}


parts = {f.GetReference(): f for f in board.GetFootprints()}
assert all(f.GetLayer() == k.F_Cu for f in parts.values())
assert "J9" not in parts and not any("5V" in n.GetNetname() for n in board.GetNetsByNetcode().values())
assert pins("J1")["1"] == "" and pins("J1")["3"] == pins("J3")["7"] == pins("J7")["2"] == "3V3"
assert pins("U1") == dict(zip("123456", ["BUCK_3V3","VIN","VIN","GND","SW","BST"]))
assert pins("J10") == {"1":"BAT+","2":"GND"}
for ref in ("H1","H2","H3"):
    assert next(iter(parts[ref].Pads())).GetDrillSize().x == k.FromMM(3)

from_bom = set()
with (root/"assembly/bom.csv").open(encoding="utf-8-sig",newline="") as src:
    for row in csv.DictReader(src):
        code = row["LCSC Part #"]
        assert code.startswith("C") and code[1:].isdigit(), row
        for ref in map(str.strip,row["Designator"].split(",")):
            assert ref not in from_bom and parts[ref].GetFPIDAsString() == row["Footprint"], ref
            from_bom.add(ref)
assert from_bom == parts.keys()-{"H1","H2","H3"}

for folder in ("checks","assembly","fabrication","renders"):
    (root/folder).mkdir(exist_ok=True)
run("drc","--exit-code-violations","-o",root/"checks/flower.rpt")
run("export","pdf","--layers","Edge.Cuts,F.Silkscreen,F.Fab,F.Cu","--mode-single",
    "--scale","1","--drill-shape-opt","2","--black-and-white","-o",root/"assembly/fit-1to1.pdf")
with tempfile.TemporaryDirectory() as temp:
    run("export","gerbers","--check-zones","--layers",
        "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,F.Paste,Edge.Cuts","-o",temp)
    run("export","drill","--excellon-separate-th","-o",temp)
    with ZipFile(root/"fabrication/flower-revB-prototype.zip","w",ZIP_DEFLATED) as z:
        for path in sorted(Path(temp).iterdir()):
            z.write(path,path.name)

with (root/"assembly/positions.csv").open("w",newline="",encoding="utf-8-sig") as file:
    writer=csv.writer(file)
    writer.writerow(["Designator","Mid X","Mid Y","Layer","Rotation"])
    for ref,f in sorted(parts.items()):
        if ref in ("H1","H2","H3"): continue
        # Match the Gerber absolute origin. Header origins often sit on pad 1;
        # use the body outline, excluding fields and user text, for the midpoint.
        shapes=[s.GetBoundingBox() for s in f.GraphicalItems()
                if isinstance(s,k.PCB_SHAPE) and s.GetLayer()==k.F_Fab]
        if not shapes: raise ValueError(f"{ref} lacks a body outline")
        x=(min(s.GetLeft() for s in shapes)+max(s.GetRight() for s in shapes))/2e6
        y=-(min(s.GetTop() for s in shapes)+max(s.GetBottom() for s in shapes))/2e6
        writer.writerow([ref,f"{x:.4f}",f"{y:.4f}","Top",f"{f.GetOrientationDegrees()%360:g}"])
for side in ("top","bottom"):
    run("render","--side",side,"--width","1050","--height","950","--background","opaque",
        "-o",root/f"renders/{side}.png")
