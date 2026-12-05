"""Refresh the component-side inspection drawing from the saved KiCad board."""
from pathlib import Path
import sys

import pcbnew as k

root = Path(__file__).resolve().parents[1] / "kicad"
sys.path.insert(0, str(root))
from pin_guide import write

board = k.LoadBoard(str(root / "flower.kicad_pcb"))
parts = {f.GetReference(): f for f in board.GetFootprints()}
write(board, parts, root / "renders/front-pin-guide.svg")
