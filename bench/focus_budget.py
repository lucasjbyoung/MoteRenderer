"""Equal-time Metal comparison for the isolated two-transmission ball chart."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile

import numpy as np

from ball_focus import chart
from focus import (ROOT, COSINE, CONE, GUIDED, MERGE, CONE_NET, CELL_NET, N, SEEDS,
                   peak_errors, references, trial, worker)

MOVES = (-20, -10, 0, 10, 20)
RUNS = (*SEEDS, 71, 503, 1427, 3923)
METHODS = (("cosine", COSINE, 0), ("cone", CONE, 0), ("guided", GUIDED, 0),
           ("cone-net", CONE_NET, 0), ("cell-net", CELL_NET, 0),
           ("wide", MERGE, 6250), ("medium", MERGE, 3125), ("fine", MERGE, 1563))
PITCH = .0025


def norm(array):
    return np.linalg.norm(array.ravel())


def flux(array):
    return np.pi*(N*PITCH)**2*array.mean(axis=(-2, -1))


def paired_error(cpu, metal):
    paired = norm(metal-cpu)/norm(cpu)
    # This chart shares 4096 camera paths per pixel between devices. The
    # 0.002 bound allows isolated disagreements at the emitter's edge.
    if not paired < .002:
        raise AssertionError(f"Production CPU/Metal disagreement {paired}")
    return paired


def analytic():
    with worker("reference") as request:
        def grids(steps, factor):
            return np.array([references(request, mm, steps, factor) for mm in MOVES]).reshape(
                len(MOVES), N*factor, N*factor)
        points = grids(32768, 1)
        delta = np.max(np.abs(points-grids(8192, 1)))
        assert delta < 3e-6, delta
        np.testing.assert_allclose(points, points[::-1, :, ::-1], atol=1e-10)
        np.testing.assert_allclose(points, points[:, ::-1], atol=1e-10)
        # Integrate over the pixels for the real pinhole worker, which jitters
        # throughout the pixel. Its linear film differs from a point probe.
        areas = grids(8192, 4).reshape(len(MOVES), N, 4, N, 4).mean(axis=(2, 4))
        diff = np.max(np.abs(flux(areas)/flux(grids(8192, 2))-1))
        assert diff < .001, diff
        print("Angular refinement max", delta, "flux refinement", diff)
        print("Receiver flux point grid", flux(points), "4x4", flux(areas), flush=True)
        return points, areas


def existing(areas):
    """Exercise the actual renderer on the whole patch without guide or merge."""
    scene = chart(1.5, .025)
    scene.update(width=N, height=N)
    scene["camera"].update(right=[2*N*PITCH, 0, 0], up=[0, 2*N*PITCH, 0])
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        source = Path(folder)/"ball.mote"
        for index in (0, 2, 4):
            scene["light"]["center"][0] = MOVES[index]*.001
            source.write_text(json.dumps(scene))
            control = None
            for backend in ("cpu", "metal"):
                samples, times = [], []
                for i, seed in enumerate((*SEEDS, SEEDS[0])):
                    out = Path(folder)/f"{index}-{backend}-{i}"
                    subprocess.run([ROOT/"build/mote-render", "render", source, "--backend", backend,
                                    "--format", "raw", "--aovs", "none", "--depth", "3", "--spp", "4096",
                                    "--roulette", "65", "--seed", str(seed), "--output", out],
                                   check=True, stdout=subprocess.DEVNULL)
                    film = np.fromfile(out/"frame.rgba", np.float32).reshape(N, N, 4)
                    assert np.isfinite(film).all() and (film[:, :, :3] == film[:, :, :1]).all()
                    samples.append(film[:, :, 0].astype(float))
                    if backend == "metal":
                        data = json.loads((out/"result.json").read_text())
                        times.append(data["performance"]["metal"]["beauty_ms"])
                assert np.array_equal(samples.pop(), samples[0])
                target = areas[index]
                measured = np.mean(samples, axis=0)
                delta = abs(flux(measured)/flux(target)-1)
                rel = norm(measured-target)/norm(target)
                print("Production", backend, MOVES[index], "mean L2", rel, "flux error", delta,
                      "median GPU ms", median(times) if times else "n/a", flush=True)
                # Each successful isolated camera path returns 3. Sum the
                # Bernoulli variances across the frame at the actual spp.
                relative_sd = np.sqrt((target*(3-target)).sum()/(4096*len(samples)))
                assert delta < 6*relative_sd/target.sum()+.001
                assert rel < 1.3*relative_sd/norm(target)+.005
                if control is None:
                    control = np.array(samples)
                else:
                    print("Production paired CPU/Metal L2", paired_error(control, np.array(samples)))


def calibrate(request, mode, radius, goal):
    count = 32 if mode == MERGE else 128
    limit = 256 if mode == MERGE else 4096
    for attempt in range(5):
        times = [trial(request, mode, 690+i, count, 0, radius)[0][0] for i in range(7)]
        elapsed = median(times)
        scale = goal/elapsed
        if .96 < scale < 1.04 or attempt == 4:
            break
        proposed = max(16 if mode == CELL_NET else 2, min(limit, round(count*scale)))
        if proposed == count:
            break
        count = proposed
    return count, elapsed


def budgets(request, name, mode, radius, ms):
    low, a = calibrate(request, mode, radius, .75*ms)
    high, b = calibrate(request, mode, radius, 1.25*ms)
    if not (low < high and a < ms < b):
        raise RuntimeError(f"{name} cannot bracket {ms:g} ms in calibration "
                           f"({low} and {high} blocks took {a:.3f} and {b:.3f} ms). "
                           "Choose a different --ms or --batch.")
    return low, high


def measure(ms, batch):
    # Independently calibrate a pair of budgets, then freeze all sample counts.
    # Rotate launch order. Never choose a path count using the observed error.
    with worker(str(batch)) as request:
        configs = []
        for _ in range(12):
            trial(request, CONE, 13, 96)
        for name, mode, radius in METHODS:
            trial(request, mode, 17, 32, 0, radius)
            for count in budgets(request, name, mode, radius, ms):
                configs.append((name, mode, radius, count))
        print("Fixed configurations", configs, flush=True)
        shape = (len(configs), len(RUNS), len(MOVES))
        costs = np.empty((*shape, 5))
        images = np.empty((*shape, N, N))
        controls = []
        for s, seed in enumerate(RUNS):
            for f, mm in enumerate(MOVES):
                controls.append(trial(request, CONE, 13, 96)[0][0])
                for j in range(len(configs)):
                    i = (j+s*len(MOVES)+f) % len(configs)
                    _, mode, radius, count = configs[i]
                    fields, film = trial(request, mode, seed, count, mm, radius)
                    costs[i, s, f] = fields
                    images[i, s, f] = np.reshape(film, (N, N))
        for i, (_, mode, radius, count) in enumerate(configs):
            for f, mm in enumerate(MOVES):
                _, replay = trial(request, mode, RUNS[0], count, mm, radius)
                assert np.array_equal(replay, images[i, 0, f].ravel())
    assert np.all(costs[:, :, :, 2] == 8456+32*batch)
    return configs, costs, images, np.array(controls)


def metrics(ref, areas, frames):
    # Residuals retain true motion in the reference. Keep the same seed
    # throughout one trajectory. Do not count a moving peak as flicker.
    residual = frames-ref
    norm2 = norm(ref)**2
    noise2 = np.var(frames, axis=0, ddof=1).sum()/norm2
    mse = norm(residual)**2/(norm2*len(RUNS))
    mean = frames.mean(axis=0)
    peak_delta, worst = peak_errors(mean.reshape(len(MOVES), -1), ref.reshape(len(MOVES), -1))
    edge = ref < .01
    tail = norm((mean-ref)[edge])/norm(ref[edge])
    def centroid(x):
        return ((x*(np.arange(N)-N//2)).sum(axis=(-2, -1))/x.sum(axis=(-2, -1)))*PITCH*1000
    shift = np.max(abs(centroid(mean)-centroid(ref)))
    temporal = np.sqrt((np.diff(residual, axis=1)**2).sum(axis=(1, 2, 3)))/norm(ref[1:])
    flicker2 = np.mean(temporal**2)
    flux_error = np.max(abs(flux(mean)/flux(areas)-1))
    assert shift < .3 and flux_error < .02 and mse < .02
    print("Signed peak errors", np.round(peak_delta, 6),
          "per-seed RMS", np.round(np.sqrt((residual**2).sum(axis=(1, 2, 3))/norm2), 6),
          "per-seed temporal RMS", np.round(temporal, 6))
    return dict(mse=mse, noise2=noise2, bias2=mse-noise2, flicker2=flicker2,
                flux=flux_error, worst_peak=worst, tail=tail, shift_mm=shift)


def bias_se(ref, pair, t):
    # Delete one complete trajectory at both work counts. Keep the time
    # interpolation fixed. This measures sampling uncertainty only.
    estimates = []
    for i in range(len(RUNS)):
        values = np.delete(pair, i, axis=1)
        mse = ((values-ref)**2).mean(axis=1)
        noise = values.var(axis=1, ddof=1)
        bias = (mse-noise).sum(axis=(1, 2, 3))/norm(ref)**2
        estimates.append((1-t)*bias[0]+t*bias[1])
    return np.std(estimates)*np.sqrt(len(estimates)-1)


def timings(ms, configs, costs, controls):
    # Do not infer clock rate from command durations. Reject inconsistent
    # pairs or drift in the median of a repeated unchanged workload.
    baseline = np.median(controls)
    groups = np.median(controls.reshape(len(RUNS), -1), axis=1)
    print("Control GPU ms p10/50/90", np.percentile(controls, [10, 50, 90]), "groups", groups)
    reasons = []
    if np.max(abs(groups/baseline-1)) > .05:
        reasons.append("control drift")
    for i in range(0, len(configs), 2):
        name, mode, _, low = configs[i]
        high = configs[i+1][-1]
        elapsed = costs[i:i+2, :, :, 0]
        a, b = np.median(elapsed, axis=(1, 2))
        pilot = 8 if mode in (GUIDED, CELL_NET) else 0
        ratio = (b/(high+pilot))/(a/(low+pilot))
        print(name, "GPU ms p10/50/90 by count", np.percentile(elapsed, [10, 50, 90], axis=(1, 2)).T,
              "cost ratio", ratio)
        if not (low < high and a < ms < b and .95 <= ratio <= 1.05):
            reasons.append(name)
    if reasons:
        raise RuntimeError(f"Unmatched GPU costs ({', '.join(reasons)}). "
                           "Use a quiet GPU or change --ms.")


def inverse_time_offset(a, b, ms):
    # Model sensitivity only. The actual variance need not follow 1/time.
    t = (ms-a)/(b-a)
    return np.sqrt(ms*((1-t)/a+t/b))-1


def save(output, status, **data):
    if output is None:
        return
    # Replace the checkpoint only after writing a complete archive.
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        archive = Path(folder)/"run.npz"
        np.savez(archive, status=status, **data)
        archive.replace(output)


def checked_measure(ms, batch, output):
    configs, costs, images, controls = measure(ms, batch)
    data = dict(frames=images, costs=costs, offsets=MOVES, seeds=RUNS, configs=configs,
                controls=controls, ms=ms, batch=batch)
    try:
        timings(ms, configs, costs, controls)
    except RuntimeError:
        save(output, "rejected", **data)
        raise
    save(output, "measured", **data)
    return data


def report(ref, areas, data):
    ms, configs, costs, images = (data[k] for k in ("ms", "configs", "costs", "frames"))
    for i in range(0, len(configs), 2):
        name = configs[i][0]
        pair = []
        for j in (i, i+1):
            gpu, wall, size, radius, stored = np.median(costs[j], axis=(0, 1))
            row = metrics(ref, areas, images[j])
            pair.append((gpu, row))
            print(name, "blocks", configs[j][-1], "GPU/wall ms", round(gpu, 5), round(wall, 5),
                  "bytes", int(size), "last radius mm", round(1000*radius, 4), "stored", stored,
                  {key: round(float(value), 9) for key, value in row.items()})
        (a, low), (b, high) = pair
        t = (ms-a)/(b-a)
        print(name, "relative RMS overestimate if MSE follows 1/time", inverse_time_offset(a, b, ms))
        fields = {k: (1-t)*low[k]+t*high[k] for k in ("mse", "noise2", "bias2", "flicker2")}
        se = bias_se(ref, images[i:i+2], t)
        print(name, "squared bias and jackknife SE", fields["bias2"], se)
        if fields["bias2"] <= 2*se:
            fields["bias2"] = -1
        print(name, "interpolation at", ms, "ms, relative RMS",
              {k: round(float(np.sqrt(v)), 6) if v >= 0 else "unresolved" for k, v in fields.items()})


def study(ms, batch, output):
    for path in (ROOT/"build/focus", ROOT/"build/mote-render"):
        if not path.is_file() or not os.access(path, os.X_OK):
            raise FileNotFoundError(f"Run make build/focus build/mote-render before timing ({path.name})")
    if output is not None:
        if not str(output).endswith(".npz"):
            output = Path(str(output)+".npz")
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"Choose a new archive path: {output}")
        with tempfile.TemporaryDirectory(dir=output.parent):
            pass
    measured = checked_measure(ms, batch, output)
    points, pixels = analytic()
    existing(pixels)
    report(points, pixels, measured)
    save(output, "accepted", points=points, areas=pixels, **measured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ms", type=float, default=2.)
    parser.add_argument("--batch", type=int, choices=(16384, 32768, 65536), default=65536)
    parser.add_argument("--output", type=Path, help="Optional local NumPy archive of linear samples")
    args = parser.parse_args()
    if not 0 < args.ms <= 100:
        parser.error("Choose a positive GPU budget up to 100 ms")
    study(args.ms, args.batch, args.output)
