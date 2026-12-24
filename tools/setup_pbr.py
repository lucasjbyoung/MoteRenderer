"""Fetch pinned optional SDKs into the ignored project build tree."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request
import venv

ROOT = Path(__file__).resolve().parents[1] / 'build/pbr'


def unpack(owner, tag, name, digest):
    dest = ROOT / name
    if dest.exists():
        raise FileExistsError(f"Refusing to replace {dest}")
    archive = ROOT / (name + '.tar.gz')
    with urllib.request.urlopen(f'https://codeload.github.com/{owner}/tar.gz/{tag}', timeout=60) as remote:
        data = remote.read()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f'Upstream archive mismatch for {name}')
    archive.write_bytes(data)
    with tarfile.open(archive) as bundle:
        prefix = bundle.getnames()[0].split('/')[0]
        bundle.extractall(ROOT, filter='data')
    if prefix != name:
        (ROOT / prefix).rename(dest)


if __name__ == '__main__':
    if sys.version_info[:2] != (3, 13) or sys.platform != 'darwin':
        raise SystemExit('Use macOS arm64 Python 3.13 for the pinned MaterialX wheel')
    ROOT.mkdir(parents=True, exist_ok=True)
    unpack('adobe/openpbr-bsdf', '38f6f0dbb012a09e7778ff133bdafbb38aac127c', 'adobe',
           '8049940b4318cb4609823d952f981fabff2412f8aa2f9bb81065b61423b6d721')
    unpack('g-truc/glm', 'refs/tags/1.0.1', 'glm-1.0.1',
           '9f3174561fd26904b23f0db5e560971cbf9b3cbda0b280f04d5c379d03bf234c')
    venv.create(ROOT / 'env', with_pip=True)
    subprocess.run([ROOT / 'env/bin/python', '-m', 'pip', 'install', '--no-cache-dir', '--no-deps',
                    '--disable-pip-version-check', '--only-binary=:all:', '--require-hashes', '-r',
                    Path(__file__).with_name('materialx-requirements.txt')], check=True)
