"""Export J-terminal CAM, placement and previews with KiCad 10's bundled Python."""
import csv
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
import pcbnew as k
from mechanical import geometry, point
from pin_guide import write as write_pin_guide

root = Path(__file__).resolve().parent
pcb = root / "flower.kicad_pcb"
board = k.LoadBoard(str(pcb))
revision = board.GetTitleBlock().GetRevision()
assert revision == "J-terminal", "Use the board with the C8465 terminal"
cli = os.environ.get("KICAD_CLI", str(Path(sys.executable).with_name("kicad-cli.exe")))


def run(*args):
    subprocess.run([cli, "pcb", *map(str, args), str(pcb)], check=True)


def pins(ref):
    return {p.GetNumber(): p.GetNetname() for p in parts[ref].Pads() if p.GetNumber()}


parts = {f.GetReference(): f for f in board.GetFootprints()}
assert all(f.GetLayer() == k.F_Cu for f in parts.values())
assert not ({"JP1","J5","J9","J11"} & parts.keys())
def check(ref,*nets):
    assert pins(ref) == dict(zip(map(str,range(1,len(nets)+1)),nets)), ref


def header(ref,x,y,dx,dy,*nets):
    check(ref,*nets)
    for i in range(len(nets)):
        p=point(parts[ref].FindPadByNumber(str(i+1)).GetPosition())
        assert abs(p-complex(x+i*dx,y+i*dy))<.002,(ref,i+1,p)


header("J1",-28.12,2.20,0,2.54,"SYS","GND","","KEY","TF_CS","","TF_CLK","BCLK","WS")
header("J2",-12.88,2.20,0,2.54,"TF_MOSI","TF_MISO","C3_DP","C3_DM","","","","MIC_SD","AMP_DIN")
header("J3",25.5,6.12,0,-2.54,"WS","BCLK","AMP_DIN","","","GND","3V3")
header("J4",-13,-11.65,0,-2.54,"3V3","TF_CS","TF_MOSI","TF_CLK","TF_MISO","GND")
header("J6",27.5,15.46,0,2.54,"BCLK","WS","GND")
header("J7",19.88,15.46,0,2.54,"MIC_SD","3V3","GND")
top=[t for t in board.GetDrawings() if isinstance(t,k.PCB_TEXT) and t.GetLayer()==k.F_SilkS]
for ref,legend in [("J1","5V GND NC IO0 IO1 IO2 IO3 IO4 IO5"),("J2","IO21 IO20 IO19 IO18 IO10 IO9 IO8 IO7 IO6"),
                   ("J3","LRC BCLK DIN GAIN SD GND VIN"),("J4","3V3 CS MOSI CLK MISO GND"),
                   ("J6","SCK WS L/R"),("J7","SD VDD GND")]:
    for i,name in enumerate(legend.split(),1):
        p=point(parts[ref].FindPadByNumber(str(i)).GetPosition())
        assert any(t.GetText()==name and abs(point(t.GetPosition())-p)<6 for t in top),(ref,i,name)
check("U1","FB","SYS","SYS","GND","SW_U1","BST_U1")
check("U2","GND","SYS","HOST","PR1","HOST","BAT_5","SYS","USB_SEL")
check("U3","BAT_5","BAT_SAFE","BAT_SAFE","GND","SW_U3","BST_U3")
check("Q1","GND","BAT_SAFE","VBAT_F")
check("SW1","GND","KEY")
check("F1","BAT+","VBAT_F")
check("L1","SW_U1","3V3")
check("L2","SW_U3","BAT_5")
check("R2","3V3","FB")
check("R3","FB","GND")
check("C9","3V3","FB")
check("C18","SYS","GND")
check("R4","HOST","PR1")
check("R5","PR1","GND")
check("R6","CC1","GND")
check("R7","CC2","GND")
check("R8","USB_SEL","SYS")
check("U4","DP","C3_DP","USB_SEL","GND","DM","C3_DM","USB_SEL","SYS")
check("D1","DP","GND","DM","DM","HOST","DP")
for ids,name in [(("A4","A9","B4","B9"),"HOST"),(("A1","A12","B1","B12","SH"),"GND"),
                 (("A6","B6"),"DP"),(("A7","B7"),"DM"),(("A5",),"CC1"),(("B5",),"CC2")]:
    assert all(pins("J8")[pin]==name for pin in ids)
mechanical_log=StringIO()
with redirect_stdout(mechanical_log):
    geometry(board)
    digest=sha256(pcb.read_bytes()).hexdigest()
    print(f"Prototype {revision}; saved Board SHA256:",digest)
    for n in ("DP","DM","C3_DP","C3_DM","BCLK","WS","AMP_DIN","MIC_SD","TF_CLK"):
        tracks=[t for t in board.GetTracks() if t.GetNetname()==n]
        lengths=[sum(k.ToMM(t.GetLength()) for t in tracks if not isinstance(t,k.PCB_VIA) and t.GetLayer()==l)
                 for l in (k.F_Cu,k.In2_Cu,k.B_Cu)]
        print(f"{n}: trace copper sum {sum(lengths):.2f} mm (F/In2/B {lengths[0]:.2f}/{lengths[1]:.2f}/{lengths[2]:.2f}); "
              f"vias {sum(isinstance(t,k.PCB_VIA) for t in tracks)}; excludes pad/via barrels and module PCB.")
print(mechanical_log.getvalue(),end="")
header("J10",-23.8,-18.3,0,5.08,"BAT+","GND")
assert parts["J10"].GetFPIDAsString() == "Flower:WJ500V_5.08_2P"
assert all(p.GetDrillSize() == k.VECTOR2I(k.FromMM(1.5),k.FromMM(1.5))
           for p in parts["J10"].Pads())
assert all("PinSocket" in f.GetFPIDAsString() for r,f in parts.items() if r.startswith("J") and r not in ("J8","J10"))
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
(root/"checks/mechanical.txt").write_text(mechanical_log.getvalue(),encoding="utf-8")
def world(p):
    z=point(p)
    return [round(z.real,6),round(-z.imag,6)]
edges=[e for e in board.GetDrawings() if e.GetLayer()==k.Edge_Cuts]
polys=k.SHAPE_POLY_SET()
assert board.GetBoardPolygonOutlines(polys,False) and polys.OutlineCount()==1 and polys.HoleCount(0)==0
chain=polys.COutline(0)
vertices=[world(chain.CPoint(i)) for i in range(chain.PointCount())]
if vertices[-1]==vertices[0]: vertices.pop()
interface={"revision":revision,"board_sha256":digest,"mm":"case XY; +Y rear",
           "outline":vertices,
           "edge":[[world(e.GetStart()),world(e.GetArcMid()) if e.GetShape()==k.SHAPE_T_ARC else None,world(e.GetEnd())]
                   for e in sorted(edges,key=lambda e:(e.GetStartX(),e.GetStartY()))],
           "pads":{r:[world(p.GetPosition()) for p in sorted(parts[r].Pads(),key=lambda p:int(p.GetNumber()))]
                   for r in ("J1","J2","J3","J4","J6","J7")},
           "anchors":{r:world(f.GetPosition()) for r,f in sorted(parts.items())}}
(root/"checks/case-interface.json").write_text(json.dumps(interface,indent=2)+"\n",encoding="utf-8")
run("export","pdf","--layers","Edge.Cuts,F.Silkscreen,F.Fab,F.Cu,User.1","--mode-single",
    "--scale","1","--drill-shape-opt","2","--black-and-white","-o",root/"assembly/fit-1to1.pdf")
with tempfile.TemporaryDirectory(prefix="cam-",dir=root/"fabrication") as temp:
    run("export","gerbers","--check-zones","--layers",
        "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,F.Paste,Edge.Cuts","-o",temp)
    run("export","drill","--excellon-separate-th","-o",temp)
    with ZipFile(root/"fabrication/flower-revJ-prototype.zip","w",ZIP_DEFLATED) as z:
        for path in sorted(Path(temp).iterdir()):
            z.write(path,path.name)

rotation_offsets={r:-90 for r in ("J1","J2","J3","J4","J6","J7")}
rotation_offsets["C18"]=180
with (root/"assembly/positions.csv").open("w",newline="",encoding="utf-8-sig") as file, \
     (root/"assembly/positions-jlc-review.csv").open("w",newline="",encoding="utf-8") as factory:
    writer, review=csv.writer(file),csv.writer(factory)
    columns=["Designator","Mid X","Mid Y","Layer","Rotation"]
    writer.writerow(columns)
    review.writerow(columns)
    for ref,f in sorted(parts.items()):
        if ref in ("H1","H2","H3"): continue
        # Match the Gerber absolute origin. Header origins often sit on pad 1;
        # use the body outline, excluding fields and user text, for the midpoint.
        shapes=[s.GetBoundingBox() for s in f.GraphicalItems()
                if isinstance(s,k.PCB_SHAPE) and s.GetLayer()==k.F_Fab]
        if not shapes: raise ValueError(f"{ref} lacks a body outline")
        x=(min(s.GetLeft() for s in shapes)+max(s.GetRight() for s in shapes))/2e6
        y=-(min(s.GetTop() for s in shapes)+max(s.GetBottom() for s in shapes))/2e6
        rotation=f.GetOrientationDegrees()
        writer.writerow([ref,f"{x:.4f}",f"{y:.4f}","Top",f"{rotation%360:g}"])
        if ref=="J10":
            a,b=(f.FindPadByNumber(i).GetPosition() for i in ("1","2"))
            x,y=k.ToMM(a.x+b.x)/2,-k.ToMM(a.y+b.y)/2
        elif ref=="SW1":
            # The manufacturer's numbered pads reference a different origin from the stem.
            a=f.FindPadByNumber("1").GetPosition()
            x,y=k.ToMM(a.x)+3.170,-k.ToMM(a.y)+1.270
        elif ref=="J8":
            # C3020560's factory datum is 2.372 mm outward from the signal row at 180°.
            a,b=(f.FindPadByNumber(i).GetPosition() for i in ("A6","A7"))
            x,y=k.ToMM(a.x+b.x)/2,-k.ToMM(a.y+b.y)/2+2.372
        precision=3 if ref in ("J8","J10","SW1") else 4
        review.writerow([ref,f"{x:.{precision}f}",f"{y:.{precision}f}","Top",
                         f"{(rotation+rotation_offsets.get(ref,0))%360:g}"])
for side in ("top","bottom"):
    run("render","--side",side,"--width","1050","--height","950","--background","opaque",
        "-o",root/f"renders/{side}.png")
write_pin_guide(board,parts,root/"renders/front-pin-guide.svg")
