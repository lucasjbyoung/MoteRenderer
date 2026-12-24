#!/bin/bash
# Optional test builds from pinned upstream sources. No host dependencies.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ${1:-} == headless || ${1:-} == viewer ]] || { echo "usage: bash usd/build-sdk.sh headless|viewer" >&2; exit 2; }
mkdir -p build/sdk
cd build/sdk
root="$PWD"
tbb=/opt/homebrew/opt/tbb
jobs=${JOBS:-12}
test -f "$tbb/include/tbb/version.h"

fetch() {
    local name=$1 revision=$2 digest=$3
    local file="$name.tar.gz" dir="$name-$revision"
    if ! test -f "$file"; then
        curl --retry 2 -fsSL "https://codeload.github.com/PixarAnimationStudios/$name/tar.gz/$revision" -o "$file"
    fi
    printf '%s  %s\n' "$digest" "$file" | shasum -a 256 -c -
    if ! test -d "$dir"; then tar xzf "$file"; fi
    if ! test -e "$name"; then ln -s "$dir" "$name"; fi
    test "$(readlink "$name")" = "$dir"
    test -f "$name/LICENSE.txt"
}
fetch OpenSubdiv 9dab8a47bfbb1388ec8388fe61f5f916e6123f38 00e668a998d304bb38f26b45b72d59209bcd780b12024b44f7d03d69731c8174
fetch OpenUSD 2095fafafd033fa23386d7ec6d58c7cc33974518 694274f5b5751ba49c229f8413b4437e83ad8cd9472fcce943de577d42d7de31
cmake -G Ninja -S OpenSubdiv -B osdb -DCMAKE_INSTALL_PREFIX="$root/local" -DCMAKE_BUILD_TYPE=Release \
    -DNO_EXAMPLES=ON -DNO_TUTORIALS=ON -DNO_REGRESSION=ON -DNO_TESTS=ON -DNO_DOC=ON \
    -DNO_CUDA=ON -DNO_OPENCL=ON -DNO_OPENGL=OFF -DNO_METAL=OFF -DNO_GLFW=ON \
    -DNO_PTEX=ON -DNO_OMP=ON -DNO_TBB=ON -DNO_GLEW=ON
cmake --build osdb -j "$jobs" --target install

if [[ $1 == viewer ]]; then
    test -d viewenv || python3 -m venv viewenv
    source viewenv/bin/activate
    python -m pip install --disable-pip-version-check --no-cache-dir --require-hashes \
        --only-binary=:all: -r ../../usd/viewer-requirements.txt
    opts=(-DPXR_ENABLE_PYTHON_SUPPORT=ON -DPXR_BUILD_USDVIEW=ON -DPython3_EXECUTABLE="$root/viewenv/bin/python")
    dest=view
    work=viewbuild
else
    opts=(-DPXR_ENABLE_PYTHON_SUPPORT=OFF -DPXR_BUILD_USDVIEW=OFF)
    dest=local
    work=usdb
fi
cmake -G Ninja -S OpenUSD -B "$work" -DCMAKE_INSTALL_PREFIX="$root/$dest" \
    -DCMAKE_PREFIX_PATH="$root/local;$tbb" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_FLAGS="-include $tbb/include/tbb/version.h" "${opts[@]}" \
    -DPXR_BUILD_TESTS=OFF -DPXR_BUILD_EXAMPLES=OFF -DPXR_BUILD_TUTORIALS=OFF \
    -DPXR_ENABLE_MATERIALX_SUPPORT=OFF -DPXR_ENABLE_GL_SUPPORT=ON -DPXR_ENABLE_METAL_SUPPORT=ON \
    -DPXR_BUILD_USD_TOOLS=ON -DPXR_BUILD_USD_VALIDATION=ON -DPXR_ENABLE_PRECOMPILED_HEADERS=ON
cmake --build "$work" -j "$jobs" --target install
