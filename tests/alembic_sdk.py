"""Check the pinned SDK against a Blender-authored cache without loading Blender into Mote."""
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PREFIX = ROOT / "build/sdk/alembic/install"


def motion_fixtures(work):
    writer = work / "write-motion"
    subprocess.run(["clang++", "-std=c++17", "-arch", "arm64", "-mmacosx-version-min=15.0",
                    "-isystem", PREFIX / "include", "-isystem", PREFIX / "include/Imath",
                    ROOT / "tests/alembic_motion.cpp", PREFIX / "lib/libAlembic.a",
                    PREFIX / "lib/libImath-3_2.a", "-o", writer], check=True)
    subprocess.run([writer, work], check=True, timeout=15)
    writer.unlink()


def generate(work):
    motion_fixtures(work)
    # Only the fixture writer gets Blender's environment. Never attach to an artist session.
    host = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
    writer = dict(os.environ, MOTE_BLENDER_OUT=str(work), TMPDIR=str(work),
                  BLENDER_USER_RESOURCES=str(work / "env"), PYTHONDONTWRITEBYTECODE="1",
                  MOTE_TEST="alembic-cache")
    subprocess.run([host, "--background", "--factory-startup", "--offline-mode", "--disable-autoexec",
                    "--python-exit-code", "1", "--python", ROOT / "tests/blender.py"],
                   cwd=work, env=writer, check=True, timeout=60, stdout=subprocess.DEVNULL)


def test(work):
    reader = work / "read-flag"
    subprocess.run(["clang++", "-std=c++17", "-arch", "arm64", "-O2", "-mmacosx-version-min=15.0",
                    "-isystem", PREFIX / "include", "-isystem", PREFIX / "include/Imath",
                    ROOT / "tests/alembic_sdk.cpp", PREFIX / "lib/libAlembic.a",
                    PREFIX / "lib/libImath-3_2.a", "-o", reader], check=True)
    assert subprocess.check_output(["lipo", "-archs", reader], text=True).strip() == "arm64"
    libraries = subprocess.check_output(["otool", "-L", reader], text=True).splitlines()[1:]
    assert {line.split()[0] for line in libraries} == {"/usr/lib/libSystem.B.dylib", "/usr/lib/libc++.1.dylib"}
    generate(work)
    cache = work / "Flag.abc"
    timings = []
    output = []
    for _ in range(6):
        start = time.monotonic()
        output.append(subprocess.check_output([reader, cache], env={"PATH": "/usr/bin:/bin"},
                                              cwd=work, timeout=10, text=True))
        timings.append(1000 * (time.monotonic() - start))
    assert len(set(output)) == 1 and "PASS" in output[0]
    print(output[0].strip())
    print(f"Flag {cache.stat().st_size} bytes, probe {reader.stat().st_size} bytes, "
          f"first {timings[0]:.2f} ms, median of next five {statistics.median(timings[1:]):.2f} ms")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="alembic-sdk-", dir=ROOT / "build") as name:
        test(Path(name))
