#!/bin/bash
# Opt-in static SDK for the separate reader. Never install into a host.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p build/sdk/vdb
cd build/sdk/vdb
dest="$PWD/install"
jobs=${JOBS:-8}
export MACOSX_DEPLOYMENT_TARGET=15.0
unset CMAKE_PREFIX_PATH PYTHONPATH DYLD_LIBRARY_PATH DYLD_FRAMEWORK_PATH
fetch_source() {
    local org=$1 name=$2 revision=$3 hash=$4
    local src="$name-$revision" archive="$name-$revision.tar.gz"
    if [[ ! -f "$archive" ]]; then
        curl --retry 2 -fsSL "https://codeload.github.com/$org/$name/tar.gz/$revision" -o "$archive.tmp"
        printf '%s  %s\n' "$hash" "$archive.tmp" | shasum -a 256 -c -
        mv "$archive.tmp" "$archive"
    fi
    printf '%s  %s\n' "$hash" "$archive" | shasum -a 256 -c -
    if [[ ! -d "$src" ]]; then tar xzf "$archive"; fi
}
vdb=openvdb-d59cb0cbb4cc48a363d21892ed2ff0f216bdc4af
tbb=oneTBB-ffcea93a2c43897055bc98b8df296ced0a5faa45
zstd=zstd-f8745da6ff1ad1e7bab384bd1f9d742439278e99
fetch_source AcademySoftwareFoundation openvdb "${vdb#*-}" 806ee5cc33aa046735c347b7230efe39f0dc72cbafb5af328a65d9aafda26eb5
fetch_source uxlfoundation oneTBB "${tbb#*-}" 24c70a9bd750579a79af79036d7a5ff19a8cc27fb8159680afa2b5886795b815
fetch_source facebook zstd "${zstd#*-}" 4b0bd1f0cfb25e61b9103c35f27395530ff5b4c0d2513a00fd745849e85ea52c
common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_INSTALL_PREFIX="$dest" -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_IGNORE_PREFIX_PATH="/opt/homebrew;/usr/local" -DBUILD_SHARED_LIBS=OFF)
cmake "${common[@]}" -S "$tbb" -B threads -DTBB_TEST=OFF -DTBB_STRICT=OFF \
    -DTBBMALLOC_BUILD=OFF -DTBBMALLOC_PROXY_BUILD=OFF -DTBB_EXAMPLES=OFF
cmake --build threads -j "$jobs" --target install
cmake "${common[@]}" -S "$zstd/build/cmake" -B codec -DZSTD_BUILD_SHARED=OFF \
    -DZSTD_BUILD_PROGRAMS=OFF -DZSTD_BUILD_TESTS=OFF -DZSTD_BUILD_CONTRIB=OFF
cmake --build codec -j "$jobs" --target install
cmake "${common[@]}" -S "$vdb" -B core -DCMAKE_PREFIX_PATH="$dest" -DTBB_DIR="$dest/lib/cmake/TBB" \
    -DZstd_ROOT="$dest" -DZSTD_USE_STATIC_LIBS=ON -DOPENVDB_CORE_SHARED=OFF -DOPENVDB_CORE_STATIC=ON \
    -DUSE_EXPLICIT_INSTANTIATION=OFF -DUSE_VCL=OFF -DOPENVDB_BUILD_BINARIES=OFF -DCMAKE_CXX_STANDARD=20
cmake --build core -j "$jobs" --target install
out="$dest/licenses"
mkdir -p "$out"
cp "$vdb/LICENSE" "$out/OpenVDB.txt"
cp "$vdb/openvdb/openvdb/COPYRIGHT" "$out/OpenVDB-copyright.txt"
cp "$vdb/RE-LICENSE_NOTE.txt" "$out/OpenVDB-relicensing.txt"
cp "$vdb/ext/THIRD-PARTY.md" "$out/OpenVDB-third-party.md"
cp "$tbb/LICENSE.txt" "$out/oneTBB.txt"
cp "$tbb/third-party-programs.txt" "$out/oneTBB-third-party.txt"
cp "$zstd/LICENSE" "$out/Zstandard.txt"
for lib in openvdb tbb zstd; do test -s "$dest/lib/lib$lib.a"; done
