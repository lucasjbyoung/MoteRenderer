"""Prepare a short Meridian shot in a new Blender factory session and time its animation output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import statistics
import subprocess
import tempfile
import time

import meridian


def compare_playback(clip, plates):
    """Check frame identity after lossy display encoding, separately from linear EXR tests."""
    import numpy as np
    from PIL import Image
    raw = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", clip,
                                   "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                  timeout=60)
    video = np.frombuffer(raw, np.uint8).reshape(96, 384, 640, 3)
    assert len({hashlib.sha256(frame).digest() for frame in video}) == 96
    errors = []
    for f in range(1, 38, 3):
        with Image.open(plates/f"Meridian-{f:04}.png") as image:
            target = np.asarray(image.convert("RGB"), dtype=np.int16)
        nearby = range(max(0, f-2), f+1)
        distances = {i: np.abs(target-video[i]).mean() for i in nearby}
        assert min(distances, key=distances.get) == f-1, (f, distances)
        errors.append(distances[f-1])
    print(f"96 distinct frames, 13 PNG matches, mean absolute RGB error {np.mean(errors):.3f} / 255")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", help="Check the Output panel on a visible desktop")
    parser.add_argument("--video", action="store_true", help="Verify the full loop with ffprobe, ffmpeg, Pillow and NumPy")
    opts = parser.parse_args()
    root = meridian.ROOT
    out = Path(tempfile.mkdtemp(prefix="meridian-output-", dir=root/"build"))
    print("Meridian output directory", out, flush=True)
    meridian.blender(out, "build")
    meridian.blender(out, "output", size=(640, 384), samples=64)
    blend = out/"Meridian Output.blend"
    cmd = [*meridian.BASE, "--disable-autoexec", "--python", str(meridian.ADAPTER), str(blend)]
    view = [*cmd, "--python", str(meridian.BUILDER)]
    env = dict(os.environ, BLENDER_USER_RESOURCES=str(out/"env"), MOTE_BLENDER_OUT=str(out),
               MOTE_TEST="output-ui", MOTE_STEP="output-ui", PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(out))
    launcher = out/"Open Meridian Output.command"
    launcher.write_text("#!/bin/zsh\nexec " + shlex.join(["env", "BLENDER_USER_RESOURCES="+str(out/"env"),
                         "MOTE_STEP=output-ui", "PYTHONDONTWRITEBYTECODE=1", *view])+"\n")
    launcher.chmod(0o700)
    print("Open with", launcher, flush=True)
    if opts.capture:
        with (out/"ui.log").open("x") as log:
            subprocess.run([*cmd[:1], "--no-window-focus", "--window-geometry", "20", "20", "1390", "910",
                            *view[1:], "--python", root/"tests/blender.py"], cwd=out, env=env, stdout=log,
                           stderr=subprocess.STDOUT, timeout=50, check=True)
        trace = (out/"ui.log").read_text()
        assert ("Blender animation panel PASS" in trace and "Mote Blender viewport" in trace
                and "Traceback" not in trace), trace[-1200:]
        print("Check the screenshot", out/"BlenderOutput.png", flush=True)
    # Keep the artist's Frames folder empty. Exercise the saved bounds with
    # a separate batch destination and check actual work by frame number.
    start = time.monotonic()
    with (out/"render.log").open("x") as log:
        subprocess.run([cmd[0], "--background", *cmd[1:], "-o", "//Check/Meridian-####", "-a"],
                       cwd=out, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    wall = time.monotonic() - start
    log = (out/"render.log").read_text()
    frames = list(range(1, 38, 3))
    assert "Traceback" not in log and log.count("Metal RT device=") == 1
    assert [int(s) for s in re.findall(r"published Combined 640x384 64 spp frame (\d+)", log)] == frames
    assert log.count("Mote Metal samples=") >= len(frames)
    assert sorted(p.name for p in (out/"Check").iterdir()) == [f"Meridian-{f:04}.png" for f in frames]
    assert len({p.read_bytes() for p in (out/"Check").iterdir()}) == len(frames)
    assert not (out/"Frames").exists()
    times = [float(s) for s in re.findall(r"Mote Blender worker ([\d.]+) ms", log)]
    print(f"{len(frames)} images in {wall:.3f} s, first worker {times[0]} ms, "
          f"warm median {statistics.median(times[1:]):.3f} ms", flush=True)
    if opts.video:
        start = time.monotonic()
        meridian.blender(out, "playback", "-a", size=(640, 384), samples=64)
        seconds = time.monotonic()-start
        clip, = (out/"Playback").glob("*.mp4")
        trace = (out/"playback.log").read_text()
        assert trace.count("Metal RT device=") == 1 and trace.count("Mote Metal samples=") >= 96
        assert [int(s) for s in re.findall(r"published Combined 640x384 64 spp frame (\d+)", trace)] == list(range(1,97))
        streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames",
            "-show_entries", "stream=codec_name,width,height,avg_frame_rate,duration,nb_read_frames",
            "-of", "json", clip], timeout=60))["streams"]
        assert streams == [dict(codec_name="h264", width=640, height=384, avg_frame_rate="24/1",
                                nb_read_frames="96", duration="4.000000")], streams
        print(f"Blender wrote 96 frames in {seconds:.3f} s", clip)
        compare_playback(clip, out/"Check")


if __name__ == "__main__":
    run()
