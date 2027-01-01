"""Validate the isolated caustic kernels. Build with make build/focus."""
from contextlib import contextmanager
from math import fsum, isfinite, pi, sqrt
from statistics import fmean
import subprocess

from ball_focus import ROOT, SEEDS, off_axis
from receiver_flux import quadrature

WORKER = ROOT / "build/focus"
COSINE, CONE, GUIDED, MERGE, MIRROR, CONE_NET, CELL_NET = range(7)
N = 33
CAP = 4 * 1024 * 1024


@contextmanager
def worker(*args):
    with subprocess.Popen([WORKER, *args], cwd=ROOT, text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc:
        if args != ("reference",):
            device = proc.stdout.readline()
            assert device.startswith("Metal RT device="), device
            print(device.strip(), flush=True)

        def request(*fields):
            print(*fields, file=proc.stdin, flush=True)
            line = proc.stdout.readline()
            assert line, "Comparison worker stopped"
            values = list(map(float, line.split()))
            assert all(isfinite(x) and x >= 0 for x in values)
            return values

        yield request
        proc.stdin.close()
        assert proc.wait() == 0


def trial(request, mode, seed, blocks, mm=0, radius=0):
    gpu, wall, size, last, stored, *film = request(mode, seed, blocks, mm, radius)
    assert gpu > 0 and wall > 0 and 0 < size <= CAP
    assert len(film) == (1024 if mode == MIRROR else N*N)
    if mode == MERGE:
        assert 0 < stored < 65536
        assert abs(last/(radius*1e-6*blocks**(-1/6))-1) < 2e-7
    else:
        assert stored == last == 0
    return (gpu, wall, size, last, stored), film


def references(request, mm, steps=32768, factor=1):
    result = request(mm, steps, factor)
    assert len(result) == (factor*N)**2
    return result


def error(a, b):
    return sqrt(fsum((x-y)**2 for x, y in zip(a, b))/fsum(x*x for x in b))


def mirror(request):
    # A perfect delta reflection has unit throughput. No direct-light term.
    profile = [quadrature("mirror", 24, (i-1.5)/4, .25) for i in range(4)]
    target = quadrature("mirror", 32)
    assert abs(target-fmean(profile)) < 1e-7
    assert target > 3*quadrature("reflection", 32)
    films = [trial(request, MIRROR, seed, 64)[1] for seed in (*SEEDS, SEEDS[0])]
    assert films.pop() == films[0]
    measured = [pi*fmean(x for film in films for j, x in enumerate(film) if j%32//8 == i)
                for i in range(4)]
    print("Lossless mirror, reference and observed flux", target, fmean(measured), measured)
    for a, b in zip(measured, profile):
        # Per strip 4 seeds * 256 pixels. Successful paths return 4 * .75.
        assert abs(a/b-1) < 6*sqrt((3*pi/b-1)/(4*256*16384))


def peak_errors(measured, reference):
    signed = []
    for image, target in zip(measured, reference):
        index = max(range(len(target)), key=target.__getitem__)
        signed.append(image[index]/target[index]-1)
    return signed, max(map(abs, signed))


def run():
    signed, worst = peak_errors([[101, 5], [5, 99]], [[100, 5], [5, 100]])
    assert sum(signed) == 0 and abs(worst-.01) < 1e-12
    with worker("reference") as request:
        centre, moved = (references(request, mm) for mm in (0, 20))
        for i in (0, 5, 10, 16):
            x = .0025*i
            assert abs(centre[N*N//2+i]-off_axis(1.5, .025, x, 65536)) < 2e-6
        assert error(centre[::-1], centre) < 1e-10
        assert error(moved[::-1], moved) > .5
    with worker() as request:
        mirror(request)
        guided = {}
        for mode, blocks, radius in ((COSINE, 96, 0), (CONE, 64, 0), (GUIDED, 48, 0),
                                      (CONE_NET, 64, 0), (CELL_NET, 48, 0),
                                      (MERGE, 24, 3125)):
            before = trial(request, mode, SEEDS[0], blocks, 0, radius)[1]
            films = [trial(request, mode, seed, blocks, 20, radius)[1] for seed in SEEDS]
            assert trial(request, mode, SEEDS[0], blocks, 0, radius)[1] == before
            mean = list(map(fmean, zip(*films)))
            print("mode", mode, "centre L2", error(before, centre), "moved mean L2",
                  error(mean, moved), "flux ratio", fmean(mean)/fmean(moved))
            assert error(before, centre) < .08
            assert error(mean, moved) < .04 and abs(fmean(mean)/fmean(moved)-1) < .01
            assert error(mean[::-1], moved) > .5
            if mode in (GUIDED, CELL_NET):
                originals = [before]+[trial(request, mode, seed, blocks)[1] for seed in SEEDS[1:]]
                residual = [b-a-(y-x) for first, second in zip(originals, films)
                            for a, b, x, y in zip(first, second, centre, moved)]
                motion = sqrt(fsum(x*x for x in residual)/(len(films)*fsum(x*x for x in moved)))
                guided[mode] = (error(mean, moved), motion)
        # Same pilot and number of final draws. Removing cell-local strata
        # must not pass just because the total flux is still correct.
        print("Guide mean and temporal residual", guided)
        assert all(a < .9*b for a, b in zip(guided[CELL_NET], guided[GUIDED]))
        assert guided[CELL_NET][0] < .008
        # The worker checks the whole permutation and brute-force gather
        # for each one-pass trial. Exercise both radius limits and the halo.
        for r in (500, 3125, 12500):
            trial(request, MERGE, 42, 1, -40, r)
    for batch in (16384, 32768, 65536):
        with worker(str(batch)) as request:
            camera, _ = trial(request, CELL_NET, 42, 16)
            single, _ = trial(request, MERGE, 42, 1, 0, 3125)
            assert camera[2] == single[2] == 8456+batch*32 and single[4] <= batch
            _, film = trial(request, MERGE, 42, 32, 0, 3125)
            assert error(film, centre) < .06
    for bad in ("3 42 257 0 1000", "3 42 1 0 12501", "2 42 4097 0 0", "6 42 15 0 0",
                "4 42 64 20 0"):
        result = subprocess.run([WORKER], cwd=ROOT, text=True, input=bad+"\n", capture_output=True)
        assert result.returncode == 1 and "Invalid trial" in result.stderr


if __name__ == "__main__":
    run()
