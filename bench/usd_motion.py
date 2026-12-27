"""Measure USD subframe interpolation against Mote. This is a transform probe only."""
import json
import math
from pathlib import Path
import subprocess
import tempfile

from pxr import Gf, Usd, UsdGeom

ROOT = Path(__file__).resolve().parents[1]
SHOT = ROOT / "fixtures/motion.mote"
TIMES = (1, 6.25, 12.5, 13, 25, 25.75, 37, 48.5, 49)


def pose(rows):
    return Gf.Matrix4d(*(v for i, row in enumerate(rows) for v in [*row, float(i == 3)]))


def reference(source, time):
    result = subprocess.check_output([ROOT / "build/mote-render", "evaluate", source, "--time", str(time)])
    return pose(next(obj["transform"] for obj in json.loads(result)["instances"] if obj.get("id") == "spire"))


def author(path, shot):
    stage = Usd.Stage.CreateNew(str(path))
    stage.SetStartTimeCode(shot["start"])
    stage.SetEndTimeCode(shot["end"])
    fps = shot["fps"][0] / shot["fps"][1]
    stage.SetTimeCodesPerSecond(fps)
    stage.SetFramesPerSecond(fps)
    matrix = UsdGeom.Xform.Define(stage, "/Matrix").AddTransformOp()
    split = UsdGeom.Xform.Define(stage, "/Split")
    precision = UsdGeom.XformOp.PrecisionDouble
    translate = split.AddTranslateOp(precision)
    orient = split.AddOrientOp(precision)
    scale = split.AddScaleOp(precision)
    track = next(t for t in shot["tracks"] if t["path"] == "/instances/@spire/transform")
    for key in track["keys"]:
        time, rows = key["time"], key["value"]
        matrix.Set(pose(rows), time)
        # Use the signed Z convention from shot::Pose. The fixture has orthogonal axes.
        axes = [Gf.Vec3d(*v) for v in rows[:3]]
        lengths = [axis.GetLength() for axis in axes]
        if Gf.Dot(Gf.Cross(axes[0], axes[1]), axes[2]) < 0:
            lengths[2] *= -1
        rotation = pose([list(v / n) for v, n in zip(axes, lengths)] + [[0, 0, 0]])
        translate.Set(Gf.Vec3d(*rows[3]), time)
        orient.Set(rotation.ExtractRotationQuat().GetNormalized(), time)
        scale.Set(Gf.Vec3d(*lengths), time)
    stage.GetRootLayer().Save()


def compare(path, refs):
    stage = Usd.Stage.Open(str(path))
    assert (stage.GetStartTimeCode(), stage.GetEndTimeCode()) == (1, 49)
    assert stage.GetTimeCodesPerSecond() == stage.GetFramesPerSecond() == 24
    for name in ("Matrix", "Split"):
        xform = UsdGeom.Xform.Get(stage, "/" + name)
        assert xform.GetTimeSamples() == [1, 25, 49]
        poses = {t: xform.GetLocalTransformation(t) for t in refs}
        errors = {t: max(abs(m[i][j] - refs[t][i][j]) for i in range(4) for j in range(4))
                  for t, m in poses.items()}
        volume = poses[13].GetDeterminant() / refs[13].GetDeterminant()
        print(path.name, name, "max coefficient error", max(errors.values()), "frame 13 volume ratio", volume)
        assert max(errors[t] for t in (1, 25, 49)) < 1e-12
        if name == "Split":
            assert max(errors.values()) < 1e-12
        else:
            assert math.isclose(volume, 0.5, rel_tol=1e-12)


if __name__ == "__main__":
    print("OpenUSD", Usd.GetVersion())
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
        mirrored = json.loads(SHOT.read_text())
        track = next(t for t in mirrored["animation"]["tracks"] if t["path"] == "/instances/@spire/transform")
        for key, height in zip(track["keys"], (1.0, 2.0, 0.5)):
            rows = key["value"]
            rows[1] = [v * height for v in rows[1]]
            rows[2] = [-v for v in rows[2]]
        variant = Path(tmp) / "reflected.mote"
        variant.write_text(json.dumps(mirrored))
        for source in (SHOT, variant):
            refs = {t: reference(source, t) for t in TIMES}
            for ext in ("usda", "usdc"):
                path = Path(tmp) / (source.stem + "." + ext)
                author(path, json.loads(source.read_text())["animation"])
                compare(path, refs)
