"""Write an original dense Wavefront lantern and its two diffuse materials."""
import math
from pathlib import Path
import sys


def write(folder, around=640, rows=512):
    folder.mkdir(parents=True, exist_ok=True)
    (folder/"Ripple.mtl").write_text("newmtl Jade\nKd 0.07 0.46 0.44\nnewmtl Ochre\nKd 0.96 0.54 0.17\n")
    path = folder/"Ripple.obj"
    with path.open("w") as out:
        out.write("mtllib Ripple.mtl\no Ripple\ns 1\n")
        for j in range(rows+1):
            t = j/rows
            envelope = math.sin(math.pi*t)
            for i in range(around):
                a = math.tau*i/around
                flute = (1+math.cos(20*a + 10*t - 3*math.sin(math.tau*t)))/2
                radius = .16 + .34*envelope**.65 + .07*envelope*flute**2
                out.write(f"v {radius*math.cos(a):.9f} {1.2*t:.9f} {radius*math.sin(a):.9f}\n")
        # Independent UV seam at +X. Share position and smoothing indices.
        for j in range(rows+1):
            for i in range(around+1):
                out.write(f"vt {i/around:.9f} {j/rows:.9f}\n")
        last = None
        for j in range(rows):
            edge = min(j, rows-1-j)
            material = "Ochre" if edge < rows/32 or rows/12 <= edge < rows/10 else "Jade"
            if material != last:
                out.write(f"usemtl {material}\n")
                last = material
            for i in range(around):
                a = j*around+i+1
                b = j*around+(i+1)%around+1
                u = j*(around+1)+i+1
                out.write(f"f {a}/{u} {a+around}/{u+around+1} {b+around}/{u+around+2} {b}/{u+1}\n")
    return path


if __name__ == "__main__":
    print(write(Path(sys.argv[1])))
