#!/bin/bash
# Opt-in Ogawa helper dependencies. Keep both static builds under build/sdk.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/sdk/alembic
cd build/sdk/alembic
prefix="$PWD/install"
jobs=${JOBS:-6}
unset CMAKE_PREFIX_PATH DYLD_LIBRARY_PATH DYLD_FRAMEWORK_PATH PYTHONPATH
export MACOSX_DEPLOYMENT_TARGET=15.0
imath=5f27ba266d3ea1565e912570c30b5eafc89959f1
abc=2bcc4e59d5ca66c41badad7713786c79dc030d4e

fetch_archive() {
    local org=$1 name=$2 revision=$3 digest=$4
    local archive="$name-$revision.tar.gz"
    if [[ ! -f "$archive" ]]; then
        curl --retry 2 -fsSL "https://codeload.github.com/$org/$name/tar.gz/$revision" -o "$archive.tmp"
        printf '%s  %s\n' "$digest" "$archive.tmp" | shasum -a 256 -c -
        mv "$archive.tmp" "$archive"
    fi
    printf '%s  %s\n' "$digest" "$archive" | shasum -a 256 -c -
    if [[ ! -d "$name-$revision" ]]; then tar xzf "$archive"; fi
}
fetch_archive AcademySoftwareFoundation Imath "$imath" b3a8de8b9dfcf4e5387e1ab3ca67c858e7fd05d1faa2e55decc3ee715e034cb8
fetch_archive alembic alembic "$abc" ed11fee7d5af88cc05de3ce3b09b268abdeabfec19ad8447ad44a50c352d7eaf

common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_INSTALL_PREFIX="$prefix"
    -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_CXX_STANDARD=17 -DBUILD_SHARED_LIBS=OFF)
cmake "${common[@]}" -S "Imath-$imath" -B math -DBUILD_TESTING=OFF -DPYTHON=OFF -DPYBIND11=OFF
cmake --build math -j "$jobs" --target install
test -f "$prefix/lib/cmake/Imath/ImathConfig.cmake"
cmake "${common[@]}" -S "alembic-$abc" -B ogawa -DImath_DIR="$prefix/lib/cmake/Imath" \
    -DALEMBIC_SHARED_LIBS=OFF -DUSE_BINARIES=ON -DUSE_TESTS=OFF -DUSE_HDF5=OFF \
    -DUSE_PYALEMBIC=OFF -DUSE_MAYA=OFF -DUSE_ARNOLD=OFF -DUSE_PRMAN=OFF
cmake --build ogawa -j "$jobs" --target install
mkdir -p "$prefix/licenses"
cp "Imath-$imath/LICENSE.md" "$prefix/licenses/Imath.md"
cp "alembic-$abc/LICENSE.txt" "$prefix/licenses/Alembic.txt"
# Retain the file-specific BSD attributions as well as the root licence.
python3 - "alembic-$abc/lib/Alembic" "$prefix/licenses/Alembic-notices.txt" <<'PYTHON'
from pathlib import Path
import sys

notices = set()
for path in Path(sys.argv[1]).rglob("*"):
    if path.suffix not in {".cpp", ".h"} or "Tests" in path.parts:
        continue
    source = path.read_text()
    if "// Copyright (c)" in source:
        start = source.index("// Copyright (c)")
        end = source.index("SUCH DAMAGE.", start) + len("SUCH DAMAGE.")
        notices.add(source[start:end])
    for line in source.splitlines():
        if line.startswith(("// By Bob Jenkins", "// MurmurHash3 was written", "// domain. The author")):
            notices.add(line)
assert len(notices) >= 10
Path(sys.argv[2]).write_text("\n\n".join(sorted(notices)) + "\n")
PYTHON
test -f "$prefix/lib/libAlembic.a"
test -x "$prefix/bin/abcls"
otool -L "$prefix/bin/abcls"
