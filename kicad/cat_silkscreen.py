"""Add the traced cat artwork without changing the saved board's routing."""
from math import cos, radians, sin, tau
from pathlib import Path

import pcbnew as k


LOGOS = {
    k.B_SilkS: ("Cat illustration", (16.25, -1.0), 17, .25),
    k.F_SilkS: ("Front cat illustration", (-25.5, -7.5), 6.5, .18),
}

# Reference-image coordinates, in the orientation seen from the printed side.
CURVES = (
    ((17,24),(18,16),(22,4),(27,0)),
    ((27,0),(32,-.5),(43,7),(48,13)),
    ((48,13),(57,11),(71,11),(85,16)),
    ((89,17),(98,11),(109,7),(114,7.5)),
    ((114,7.5),(118,8),(121,23),(120,36)),
    ((121,39),(130,54),(133,82),(110,95)),
    ((110,95),(115,102),(120,112),(122,117)),
    ((16,27),(0,41),(-8,73),(14,86)),
    ((12,96),(10,103),(9,112),(9,117)),
    ((23,90),(56,77),(59,103),(27,114)),
    ((72,115),(43,103),(61,75),(91,101)),
    ((12,49),(17,49.5),(22,50.5),(27,52.5)),
    ((10,61),(14,59.5),(20,58.5),(25,58)),
    ((93,61),(99,60),(106,60),(113,61)),
    ((93,68),(100,70),(105,72.5),(110,75)),
    ((50,50),(49,55),(55,56.5),(57.5,50.5)),
    ((57.5,50.5),(59,56),(65,56.5),(65.5,51.5)),
)
EYES = ((39.9,44.1,3.8,5.0,13),(78.1,49.2,4.0,5.3,12))


def add_cat(board, layer):
    name, origin, width, stroke = LOGOS[layer]
    if any(group.GetName() == name for group in board.Groups()):
        return False
    group = k.PCB_GROUP(board)
    group.SetName(name)
    board.Add(group)
    scale = width/127.5
    direction = -1 if layer == k.B_SilkS else 1

    def point(x,y):
        # KiCad stores coordinates looking from the front.
        return k.VECTOR2I(k.FromMM(100+origin[0]+direction*(x-63.75)*scale),
                          k.FromMM(100+origin[1]+(y-58.5)*scale))

    def shape(kind):
        item = k.PCB_SHAPE(board)
        item.SetShape(kind)
        item.SetLayer(layer)
        item.SetWidth(k.FromMM(stroke))
        return item

    def attach(item):
        board.Add(item)
        group.AddItem(item)

    for curve in CURVES:
        start,c1,c2,end = (point(*p) for p in curve)
        item = shape(k.SHAPE_T_BEZIER)
        item.SetStart(start)
        item.SetEnd(end)
        item.SetBezierC1(c1)
        item.SetBezierC2(c2)
        item.RebuildBezierToSegmentsPointsList(k.FromMM(.01))
        attach(item)
    for x,y,rx,ry,angle in EYES:
        c,s = cos(radians(angle)),sin(radians(angle))
        points = []
        for i in range(32):
            u,v = rx*cos(i*tau/32),ry*sin(i*tau/32)
            points.append(point(x+c*u-s*v,y+s*u+c*v))
        item = shape(k.SHAPE_T_POLY)
        item.SetPolyPoints(points)
        item.SetFilled(True)
        attach(item)
    return True


def add_cats(board):
    return any([add_cat(board, layer) for layer in LOGOS])


def verify_cats(board):
    for layer, (name, _, _, _) in LOGOS.items():
        groups = [group for group in board.Groups() if group.GetName() == name]
        if len(groups) != 1:
            raise ValueError(f"Expected one {name} group")
        items = groups[0].GetItems()
        if len(items) != len(CURVES)+len(EYES) or any(item.GetLayer() != layer for item in items):
            raise ValueError(f"{name} is incomplete or on the wrong layer")


if __name__ == "__main__":
    path = Path(__file__).with_name("flower.kicad_pcb")
    saved = k.LoadBoard(str(path))
    changed = add_cats(saved)
    verify_cats(saved)
    if changed and not k.SaveBoard(str(path),saved):
        raise OSError(f"Could not save {path}")
