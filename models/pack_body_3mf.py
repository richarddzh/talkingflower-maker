"""Package the final binary body STL as an indexed, plain-ZIP Core 3MF."""
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import struct
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def pack_body_3mf(stl, piece="body"):
    count, = struct.unpack_from("<I", stl, 80)
    if not count or len(stl) != 84 + 50 * count:
        raise ValueError("Expected complete binary body STL")

    vertices, faces = {}, []
    for row in struct.iter_unpack("<12fH", stl[84:]):
        v1, v2, v3 = (vertices.setdefault(row[i:i+3], len(vertices)) for i in (3, 6, 9))
        faces.append(f'<triangle v1="{v1}" v2="{v2}" v3="{v3}"/>')

    def decimal(value):
        return format(Decimal(repr(value)), "f") if value else "0"

    # Do not round the thin loft facets to a second grid before import.
    points = [f'<vertex x="{decimal(x)}" y="{decimal(y)}" z="{decimal(z)}"/>' for x, y, z in vertices]
    model = "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" unit="millimeter" xml:lang="en-US">',
        f'<resources><object id="1" type="model" name="Talking Flower {piece}"><mesh><vertices>',
        *points, '</vertices><triangles>', *faces,
        '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>',
    ])
    types = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/></Types>'
    )
    relations = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
    )
    blob = BytesIO()
    with ZipFile(blob, "w", allowZip64=False) as archive:
        for name, contents in (("[Content_Types].xml", types), ("_rels/.rels", relations), ("3D/3dmodel.model", model)):
            archive.writestr(ZipInfo(name), contents.encode("utf-8"), compress_type=ZIP_DEFLATED)
    return blob.getvalue()


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    (root/"body.3mf").write_bytes(pack_body_3mf((root/"body.stl").read_bytes()))
