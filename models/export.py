"""Export printable meshes and orthographic previews from the same source."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import os
import shutil
import subprocess
from pack_body_3mf import pack_body_3mf
from sync_carrier import sync

root = Path(__file__).resolve().parent
exe = os.environ.get("OPENSCAD") or shutil.which("openscad") or r"C:\Program Files\OpenSCAD\openscad.com"
(root/"renders").mkdir(exist_ok=True)


def export(part, target, *args):
    result = subprocess.run([exe, "-o", str(root/target), "-D", f'part="{part}"',
                             *args, str(root/"flower.scad")], capture_output=True, text=True)
    log=result.stdout+result.stderr
    if result.returncode or "ERROR:" in log or "WARNING:" in log:
        raise RuntimeError(f"{target}: {log}")


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--piece", action="append", choices=("body", "lid", "horn"),
                    help="Refresh only this printable part and the previews; repeat for multiple parts")
parser.add_argument("--guide-only", action="store_true", help="Render just the assembly guide views (no mesh export)")
parser.add_argument("--previews-only", action="store_true", help="Refresh all views without rewriting any print files")
parser.add_argument("--print-only", action="store_true", help="Export printable solids without regenerating previews")
args=parser.parse_args()
sync()
guide_views=[
    ("body-inside","body","32,0,18"), ("body-bottom","body","150,0,18"), ("body-side","body","83,0,100"),
    ("lid-outer","lid","47,0,26"), ("lid-inner","lid","145,0,18"), ("lid-edge","lid","83,0,70"),
    ("horn-mouth","horn","79,0,0"), ("horn-profile","horn","85,0,90"), ("horn-throat","horn","147,0,200"),
    ("screw-map","screw-map","9,0,0"), ("usb-service","usb-service","48,0,190"),
    ("battery-service","battery-service","65,0,175"), ("key-service","key-service","83,0,4"),
]
def render(view,part,camera):
    if view in ("key-service","soundpath"):
        size,pose=(("900,600","14,-165,29.5,14,0,29.5") if view=="key-service" else
                   ("1000,960","320,-12,74,0,0,59"))
        export(part,"renders/"+view+".png","-D","preview_meshes=true","--imgsize="+size,
               "--colorscheme=Tomorrow","--projection=o","--camera="+pose)
        return
    export(part,"renders/"+view+".png","-D","preview_meshes=true","--imgsize=900,840" if (view,part,camera) in guide_views else "--imgsize=1000,960",
           "--colorscheme=Tomorrow","--projection=o","--viewall","--autocenter","--camera=0,0,0,"+camera+",360")
def print_piece(piece):
    export(piece,piece+".stl","--export-format","binstl")
    if piece == "body":
        (root/"body.3mf").write_bytes(pack_body_3mf((root/"body.stl").read_bytes()))
    else:
        export(piece,piece+".3mf")


views=[("assembly","assembly","65,0,22"), ("front","assembly","79,0,0"),
                           ("side","assembly","88,0,90"), ("rear","rear","38,0,28"),
                           ("wiring","wiring","20,0,187"), ("soundpath","soundpath","82,0,85"),
                           ("exploded","exploded","67,0,36"), *guide_views]
with ThreadPoolExecutor(max_workers=3) as pool:
    if not (args.guide_only or args.previews_only):
        list(pool.map(print_piece,args.piece or ("body","lid","horn")))
    if not args.print_only:
        list(pool.map(lambda v:render(*v), guide_views if args.guide_only else views))
