"""Original static editor fixture. Writes only to the requested scratch directory."""
from pathlib import Path
from struct import pack
import sys
import zlib


def png(colors):
    def record(tag, data):
        return pack(">I", len(data)) + tag + data + pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\0"+bytes(row) for row in colors)
    return (b"\x89PNG\r\n\x1a\n" + record(b"IHDR", pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
            + record(b"IDAT", zlib.compress(rows)) + record(b"IEND", b""))


def chunk(tag, *parts):
    data = b"".join(parts)
    return pack("<HI", tag, len(data)+6)+data


def name(text):
    return text.encode("ascii")+b"\0"


def assembly(texture=r"maps\grid.png", invalid=False, smooth=1, local=False, second_map=None):
    def material(label, color, path=None):
        return chunk(0xafff, chunk(0xa000, name(label)),
                     chunk(0xa020, chunk(0x12, bytes(color))),
                     chunk(0xa200, chunk(0xa300, name(path))) if path else b"")
    def vertices(points):
        return chunk(0x4110, pack("<H", len(points)), *(pack("<3f", *p) for p in points))
    def faces(indices, groups, masks):
        return chunk(0x4120, pack("<H", len(indices)), *(pack("<4H", *f, 7) for f in indices),
                     *(chunk(0x4130, name(k), pack("<H", len(v)), *(pack("<H", i) for i in v))
                       for k, v in groups.items()), chunk(0x4150, *(pack("<I", m) for m in masks)))
    points = [(-1,0,0),(1,0,0),(1,1.5,0),(-1,0,0),(1,1.5,0),(-1,1.5,.75)]
    if not local:
        points = [(x+.25, -z, y+.25) for x,y,z in points]
    fold = chunk(0x4000, name("Fold"), chunk(0x4100,
        faces([(0,1,2),(3,4,6 if invalid else 5)], {"Grid":[0],"Copper":[1]}, [1,smooth]),
        vertices(points), chunk(0x4140, pack("<H12f", 6, 0,0, 1,0, 1,1, .25,0, .75,1, 0,1)),
        chunk(0x4160, pack("<12f", 1,0,0, 0,0,1, 0,-1,0, .25,0,.25))))
    floor = chunk(0x4000, name("Plinth"), chunk(0x4100,
        vertices([(-2,-2,0),(2,-2,0),(2,2,0),(-2,2,0)]),
        faces([(0,1,2),(0,2,3)], {"Slate":[0,1]}, [0,0])))
    return chunk(0x4d4d, chunk(2, pack("<I", 3)), chunk(0x3d3d,
        chunk(0x0100, pack("<f", .5)), fold, floor,
        material("Grid", (255,255,255), texture), material("Copper", (215,65,23), second_map),
        material("Slate", (31,48,70)),
        chunk(0x4000, name("Lens"), chunk(0x4700, pack("<8f", 0,-4,2, 0,0,0, 0,45))),
        chunk(0x4000, name("Point"), chunk(0x4600, pack("<3f", 3,2,5))),
        chunk(0x7777, b"skipped")), chunk(0xb000, chunk(0xb008, pack("<II", 0,60))))


def write(folder):
    folder = Path(folder)
    (folder/"maps").mkdir(parents=True, exist_ok=True)
    (folder/"maps/grid.png").write_bytes(png([[255,0,0, 0,255,0],[0,0,255, 255,255,255]]))
    (folder/"fold.3ds").write_bytes(assembly())


if __name__ == "__main__":
    write(sys.argv[1])
