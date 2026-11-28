"""Export printable meshes and orthographic previews from the same source."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess

root = Path(__file__).resolve().parent
exe = os.environ.get("OPENSCAD") or shutil.which("openscad") or r"C:\Program Files\OpenSCAD\openscad.com"
(root/"renders").mkdir(exist_ok=True)


def export(part, target, *args):
    result = subprocess.run([exe, "-o", str(root/target), "-D", f'part="{part}"',
                             *args, str(root/"flower.scad")], capture_output=True, text=True, check=True)
    if "ERROR:" in result.stderr or "WARNING:" in result.stderr:
        raise ValueError(result.stderr)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--piece", choices=("body", "lid", "horn"), help="Only refresh this printable part and the previews")
piece_arg = parser.parse_args().piece
for piece in ([piece_arg] if piece_arg else ["body", "lid", "horn"]):
    export(piece, piece+".stl", "--export-format", "binstl")
    export(piece, piece+".3mf")
for view, part, camera in [("assembly","assembly","65,0,22"), ("front","assembly","68,0,0"),
                           ("side","assembly","88,0,90"), ("rear","rear","38,0,28"),
                           ("wiring","wiring","20,0,187"), ("soundpath","soundpath","82,0,85"),
                           ("exploded","exploded","67,0,36")]:
    export(part,"renders/"+view+".png","--imgsize=1000,960","--colorscheme=Tomorrow",
           "--projection=o","--viewall","--autocenter","--camera=0,0,0,"+camera+",360")
