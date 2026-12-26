"""Run from root after make app. Time density profiles and verify raw films."""
import argparse
import json
from pathlib import Path
from statistics import median
import tempfile

from regions import compare
from strands import ROOT, draw


def profiles(folder, earlier, backend, width, height, spp):
    scene = ROOT / "fixtures/solstice.mote"
    doc = json.loads(scene.read_bytes())
    paths = {"uniform": scene}
    for profile in ("bank", "billows"):
        doc["medium"]["density"] = dict(profile=profile, scale=1.5)
        path = folder / (profile + ".mote")
        path.write_text(json.dumps(doc))
        paths[profile] = path

    films, times = {}, {name: [] for name in paths}
    for i in range(6):
        for name in (reversed(paths) if i % 2 else paths):
            label = f"{backend}-{width}-{i}-{name}"
            film, gpu = draw(folder, paths[name], label, width, height, spp, backend, quiet=True)
            result = json.loads((folder/label/"result.json").read_bytes())
            field = result["medium_stats"]["density"]
            assert field["profile"] == name and field["bytes"] <= 1024**2
            if not i:
                films[name] = film
            else:
                assert films[name] == film
                times[name].append((result["render_ms"], gpu or 0))
    assert len({film[0] for film in films.values()}) == 3
    assert len({film[1] for film in films.values()}) == 1
    if earlier:
        old, _ = draw(folder, scene, f"prior-{backend}-{width}", width, height, spp,
                      backend, cli=earlier, quiet=True)
        assert old == films["uniform"]
        print("Original uniform colour and geometry match the previous worker")
    for name, samples in times.items():
        render, gpu = map(median, zip(*samples))
        print(f"{backend} {width}x{height} {spp} spp {name} median render {render:.3f} ms"
              + (f", GPU beauty {gpu:.3f} ms" if gpu else ""), flush=True)
    return paths["billows"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, help="Previous CLI with matching shader sources")
    before = parser.parse_args().before
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        profiles(Path(tmp), before, "cpu", 80, 50, 32)
        billows = profiles(Path(tmp), before, "metal", 480, 300, 256)
        compare("metal", billows, 480, 300, 256, (198, 64, 129, 161), 1)
