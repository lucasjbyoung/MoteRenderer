"""Populate the ignored FBX reader cache from one verified upstream revision."""
import hashlib
from pathlib import Path
import subprocess
import tempfile

REVISION = "29903ab594e6c569e41ec1bf683aff23a5356116"
FILES = {
    "ufbx.c": "fec0fc4fc19b5448bda73107a55ad3a64f84a05db87137f00d1cb06e77216f97",
    "ufbx.h": "8143498efaf5d79b78366e1c5017cf6a43302b0d3f80837d051530571ba9ce65",
}


def fetch():
    cache = Path(__file__).resolve().parents[1] / "build/ufbx"
    cache.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        path = cache / name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            continue
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            part = Path(folder) / name
            subprocess.run(["curl", "--fail", "--silent", "--show-error", "--retry", "2",
                            "--max-time", "90", "--output", str(part),
                            f"https://raw.githubusercontent.com/ufbx/ufbx/{REVISION}/{name}"], check=True)
            if hashlib.sha256(part.read_bytes()).hexdigest() != digest:
                raise SystemExit(f"Unexpected SHA-256 for {name}")
            part.replace(path)


if __name__ == "__main__":
    fetch()
