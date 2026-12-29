"""Independent display and timestamp checks. Requires local ffmpeg, ffprobe, Pillow and NumPy."""
import argparse
import base64
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode()


def chart(folder, count):
    # Author asymmetric corner marks, neutral greys and saturated patches.
    # These images are intentionally independent of Mote's preview transform.
    folder.mkdir()
    colours = np.array([[[235,20,36],[20]*3,[92]*3,[7,67,220]],
                        [[110]*3,[155]*3,[226]*3,[254]*3],
                        [[5,215,24],[12]*3,[47]*3,[255,225,4]]],dtype=np.uint8)
    rgb = colours.repeat(64,0).repeat(64,1)
    info = dict(start=-2,end=-2+(count-1)*3,step=3,count=count,fps=[24000,1001],settings=dict(width=256,height=192))
    data = json.dumps(dict(range=info,scene="marks",version=1,build="fixture")).encode()
    (folder/"sequence.json").write_bytes(data)
    for i in range(count):
        frame = -2+i*3
        dest = folder/f"frame-{frame}"
        dest.mkdir()
        pixels = rgb.copy()
        pixels[8:24,80:96] = (i*31)%256
        Image.fromarray(pixels).save(dest/"frame.png")
        (dest/"result.json").write_text("{}")
        manifest = dict(sequence=digest(data),frame=frame,files={f.name:digest(f.read_bytes()) for f in dest.iterdir()})
        (dest/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,separators=(",",":")).replace("/","\\/"))


def decode(path, w, h, count, rate, steps, codec):
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-of","json",
        "-show_entries","stream=codec_name,color_transfer,color_space,color_primaries,width,height,time_base,duration_ts:packet=pts,duration",path]))
    stream, = info["streams"]
    assert (stream["width"],stream["height"])==(w,h)
    assert stream["codec_name"]==("h264" if codec=="h264" else "prores")
    assert stream["color_transfer"]=="iec61966-2-1" and stream["color_space"]==stream["color_primaries"]=="bt709"
    scale = Fraction(stream["time_base"])
    t = 0
    for sample,duration in zip(info["packets"],steps,strict=True):
        assert (sample["pts"]*scale,sample["duration"]*scale)==(t/rate,duration/rate),sample
        t += duration
    assert stream["duration_ts"]*scale==t/rate
    data = subprocess.check_output(["ffmpeg","-v","error","-i",path,"-fps_mode","passthrough",
                                    "-pix_fmt","rgb24","-f","rawvideo","-"])
    return np.frombuffer(data,np.uint8).reshape(count,h,w,3).astype(np.float32)


def run(cli,work,scene):
    drift = work/"Drift"
    subprocess.run([cli,"sequence",scene,"--backend","metal","--spp","64","--width","320","--height","180",
                    "--hit-order","stable","--format","images","--seed","42","--start","1","--end","37",
                    "--step","3","--output",drift],check=True,stdout=subprocess.DEVNULL)
    marks = work/"Chart"
    chart(marks,3)
    for folder,frames,rate in ((drift,list(range(1,38,3)),Fraction(24)),(marks,[-2,1,4],Fraction(24000,1001))):
        reference = np.array([np.asarray(Image.open(folder/f"frame-{f}/frame.png").convert("RGB")) for f in frames],np.float32)
        n,h,w,_ = reference.shape
        for codec,ext in (("h264","mp4"),("prores422","mov"),("prores4444","mov")):
            for timing in ("timeline","consecutive"):
                out = work/f"{folder.name}-{codec}-{timing}.{ext}"
                proc = subprocess.run(["/usr/bin/time","-l",cli,"export-movie",folder,"--codec",codec,
                                      "--timing",timing,"--output",out],capture_output=True,text=True)
                assert proc.returncode==0,proc.stderr
                rss = int(re.search(r"(\d+)\s+maximum resident set size",proc.stderr)[1])/2**20
                result = json.loads(proc.stdout)
                steps = [3]*(n-1)+[1] if timing=="timeline" else [1]*n
                decoded = decode(out,w,h,n,rate,steps,codec)
                error = np.abs(reference-decoded)
                print(folder.name,codec,timing,f'{result["export_ms"]:.2f} ms {rss:.1f} MiB {out.stat().st_size} B',
                      f'MAE {error.mean():.3f} RMS {np.sqrt((error**2).mean()):.3f} peak {error.max():.0f}')
                if codec == "prores4444":
                    assert error.max()<=4, "Unexpected loss in RGB movie"
                if folder == marks:
                    patches = error[:,32::64,32::64]
                    print("  centre patch maximum",patches.max())
                    assert patches.max()<=8
                else:
                    # Each decoded frame must match its source more closely than any other frame.
                    for i,image in enumerate(decoded):
                        assert np.mean(abs(reference-image),axis=(1,2,3)).argmin()==i
    long = work/"Long"
    chart(long,160)
    target = work/"cancel.mp4"
    cmd = [cli,"export-movie",long,"--output",target]
    with subprocess.Popen(cmd,stderr=subprocess.PIPE,stdout=subprocess.DEVNULL,text=True) as proc:
        start = time.monotonic()
        while not any(work.glob(".mote-*/cancel.mp4")):
            assert proc.poll() is None and time.monotonic()-start<10
            time.sleep(.001)
        proc.terminate()
        error = proc.communicate(timeout=10)[1]
        assert proc.returncode==1 and "cancelled" in error,error
    assert not target.exists() and not any(work.glob(".mote-*"))
    p = subprocess.run(["/usr/bin/time","-l",*cmd],capture_output=True,text=True,check=True)
    rss = int(re.search(r"(\d+)\s+maximum resident set size",p.stderr)[1])/2**20
    print("Interrupted encode, clean retry",json.loads(p.stdout)["count"],f"frames {rss:.1f} MiB PASS")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--scene",type=Path,default=ROOT/"build/app/examples/Drift.mote")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        run(args.cli,Path(tmp),args.scene)
