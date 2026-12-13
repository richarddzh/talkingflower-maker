"""Export the low-cost board's fabrication files, placement and previews."""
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
from cat_silkscreen import verify_cats
from jlc_assembly import pack as pack_assembly
from mechanical import TF_CENTER_FROM_ROW, TF_SIZE, TF_STACK, TF_STACK_STANDARD, geometry, point
from pin_guide import write as write_pin_guide
from profile_geometry import MODULE, MOUNTS
from generate import BRAND, LEGENDS, REVISION

root = Path(__file__).resolve().parent
pcb = root / "flower.kicad_pcb"
board = k.LoadBoard(str(pcb))
revision = board.GetTitleBlock().GetRevision()
assert revision == REVISION and board.GetCopperLayerCount() == 2
verify_cats(board)
cli = os.environ.get("KICAD_CLI", str(Path(sys.executable).with_name("kicad-cli.exe")))


def run(*args):
    subprocess.run([cli, "pcb", *map(str, args), str(pcb)], check=True)


def pins(ref):
    return {p.GetNumber(): p.GetNetname() for p in parts[ref].Pads() if p.GetNumber()}


parts = {f.GetReference(): f for f in board.GetFootprints()}
assert all(f.GetLayer() == k.F_Cu for f in parts.values())
assert set(parts) == {*MOUNTS,"J1","J2","J3","J4","J6","J7","J10","SW1"}
assert sum(p.GetAttribute()==k.PAD_ATTRIB_PTH for f in parts.values() for p in f.Pads()) == 41
assert all(p.GetAttribute() in (k.PAD_ATTRIB_PTH,k.PAD_ATTRIB_NPTH) for f in parts.values() for p in f.Pads())
def check(ref,*nets):
    assert pins(ref) == dict(zip(map(str,range(1,len(nets)+1)),nets)), ref


def header(ref,x,y,dx,dy,*nets):
    check(ref,*nets)
    for i in range(len(nets)):
        p=point(parts[ref].FindPadByNumber(str(i+1)).GetPosition())
        assert abs(p-complex(x+i*dx,y+i*dy))<.002,(ref,i+1,p)


header("J1",-28.22,-2.3,0,2.54,"5V","GND","3V3","KEY","AMP_SD","AMP_GAIN","TF_CLK","BCLK","WS")
header("J2",-12.98,-2.3,0,2.54,"TF_MOSI","TF_MISO","","","","","TF_CS","MIC_SD","AMP_DIN")
header("J3",28.15,7.02,0,-2.54,"WS","BCLK","AMP_DIN","AMP_GAIN","AMP_SD","GND","5V")
header("J4",5.7,2,-2.54,0,"GND","3V3","TF_CS","TF_CLK","TF_MOSI","TF_MISO")
header("J6",27.5,15.46,0,2.54,"BCLK","WS","GND")
header("J7",19.88,15.46,0,2.54,"MIC_SD","3V3","GND")
top=[t for t in board.GetDrawings() if isinstance(t,k.PCB_TEXT) and t.GetLayer()==k.F_SilkS]
for ref,(legend,_) in LEGENDS.items():
    for i,name in enumerate(legend,1):
        p=point(parts[ref].FindPadByNumber(str(i)).GetPosition())
        deltas=(point(t.GetPosition())-p for t in top if t.GetText()==name)
        assert any(abs(d.real)<(1 if ref=="J4" else 7)
                   and abs(d.imag)<(7 if ref=="J4" else 1) for d in deltas),(ref,i,name)
check("SW1","GND","KEY")
assert not any("IO" in t.GetText() for t in top)
for silk in (k.F_SilkS,k.B_SilkS):
    wordmark,=[t for t in board.GetDrawings() if isinstance(t,k.PCB_TEXT) and t.GetText()==BRAND and t.GetLayer()==silk]
    assert wordmark.IsMirrored()==(silk==k.B_SilkS)
assert any(t.GetText()=="SW1 KEY io0" and abs(point(t.GetPosition())-point(parts["SW1"].GetPosition()))<10
           for t in top)
mechanical_log=StringIO()
with redirect_stdout(mechanical_log):
    geometry(board)
    digest=sha256(pcb.read_bytes()).hexdigest()
    print(f"Prototype {revision}; saved Board SHA256:",digest)
    print("Two copper layers; 0 SMT placements and 8 through-hole placements (41 soldered through pads).")
    for n in ("5V","3V3","BCLK","WS","AMP_DIN","MIC_SD","TF_CLK"):
        tracks=[t for t in board.GetTracks() if t.GetNetname()==n]
        lengths=[sum(k.ToMM(t.GetLength()) for t in tracks if not isinstance(t,k.PCB_VIA) and t.GetLayer()==l)
                 for l in (k.F_Cu,k.B_Cu)]
        print(f"{n}: trace copper sum {sum(lengths):.2f} mm (F/B {lengths[0]:.2f}/{lengths[1]:.2f}); "
              f"vias {sum(isinstance(t,k.PCB_VIA) for t in tracks)}; excludes pad/via barrels and module PCB.")
print(mechanical_log.getvalue(),end="")
header("J10",-13.3,24,3.5,0,"5V","GND")
assert parts["J10"].GetFPIDAsString() == "Flower:KF350_3.5_2P"
assert all(p.GetDrillSize() == k.VECTOR2I(k.FromMM(1),k.FromMM(1))
           for p in parts["J10"].Pads())
assert all("PinSocket" in f.GetFPIDAsString() for r,f in parts.items() if r.startswith("J") and r!="J10")
for ref in MOUNTS:
    assert next(iter(parts[ref].Pads())).GetDrillSize().x == k.FromMM(3)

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
           "power_module_xy":[[MODULE[0],-MODULE[3]],[MODULE[2],-MODULE[1]]],
           "tf_size":TF_SIZE,"tf_center_from_row":TF_CENTER_FROM_ROW,"tf_stack":TF_STACK,
           "tf_stack_standard":TF_STACK_STANDARD,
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
        "F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts","-o",temp)
    run("export","drill","--excellon-separate-th","-o",temp)
    with ZipFile(root/"fabrication/flower-low-cost-pcb.zip","w",ZIP_DEFLATED) as z:
        for path in sorted(Path(temp).iterdir()):
            z.write(path,path.name)

rotation_offsets={r:-90 for r in ("J1","J2","J3","J4","J6","J7")}
with (root/"assembly/positions.csv").open("w",newline="",encoding="utf-8-sig") as file, \
     (root/"assembly/positions-jlc-review.csv").open("w",newline="",encoding="utf-8") as factory:
    writer, review=csv.writer(file),csv.writer(factory)
    columns=["Designator","Mid X","Mid Y","Layer","Rotation"]
    writer.writerow(columns)
    review.writerow(columns)
    for ref,f in sorted(parts.items()):
        if ref in MOUNTS: continue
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
        precision=3 if ref in ("J10","SW1") else 4
        review.writerow([ref,f"{x:.{precision}f}",f"{y:.{precision}f}","Top",
                         f"{(rotation+rotation_offsets.get(ref,0))%360:g}"])
for side in ("top","bottom"):
    run("render","--side",side,"--width","1050","--height","950","--background","opaque",
        "-o",root/f"renders/{side}.png")
write_pin_guide(board,parts,root/"renders/front-pin-guide.svg")

pack_assembly(root, board)
