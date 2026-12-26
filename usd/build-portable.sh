#!/bin/bash
# Build a separate arm64 SDK. Never install into the system or a host SDK.
set -euo pipefail
cd "$(dirname "$0")/.."
plugins="$PWD/usd/portable-plugins.cmake"
cache="$PWD/build/sdk"
mkdir -p "$cache/portable"
cd "$cache/portable"
root="$PWD"
dest="$root/install"
jobs=${JOBS:-14}
export MACOSX_DEPLOYMENT_TARGET=15.0
unset DYLD_LIBRARY_PATH DYLD_FRAMEWORK_PATH PXR_PLUGINPATH_NAME PYTHONPATH CMAKE_PREFIX_PATH
common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$dest"
    -DCMAKE_OSX_DEPLOYMENT_TARGET=15.0 -DCMAKE_OSX_ARCHITECTURES=arm64
    -DCMAKE_IGNORE_PREFIX_PATH="/opt/homebrew;/usr/local" -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_SHARED_LINKER_FLAGS="-Wl,-headerpad_max_install_names")

fetch() {
    local org=$1 name=$2 revision=$3 digest=$4
    local file="$cache/$name.tar.gz" folder="$name-$revision"
    if [[ ! -f "$file" ]]; then
        curl --retry 2 -fsSL "https://codeload.github.com/$org/$name/tar.gz/$revision" -o "$file.tmp"
        mv "$file.tmp" "$file"
    fi
    printf '%s  %s\n' "$digest" "$file" | shasum -a 256 -c -
    if [[ ! -d "$folder" ]]; then tar xzf "$file"; fi
    test -f "$folder/LICENSE.txt"
    if [[ ! -e "$name" ]]; then ln -s "$folder" "$name"; fi
    test "$(readlink "$name")" = "$folder"
}
fetch uxlfoundation oneTBB ffcea93a2c43897055bc98b8df296ced0a5faa45 24c70a9bd750579a79af79036d7a5ff19a8cc27fb8159680afa2b5886795b815
fetch PixarAnimationStudios OpenSubdiv 9dab8a47bfbb1388ec8388fe61f5f916e6123f38 00e668a998d304bb38f26b45b72d59209bcd780b12024b44f7d03d69731c8174
fetch PixarAnimationStudios OpenUSD 2095fafafd033fa23386d7ec6d58c7cc33974518 694274f5b5751ba49c229f8413b4437e83ad8cd9472fcce943de577d42d7de31

cmake "${common[@]}" -S oneTBB -B threads -DCMAKE_SKIP_BUILD_RPATH=ON -DTBB_TEST=OFF -DTBB_STRICT=OFF \
    -DTBBMALLOC_BUILD=OFF -DTBBMALLOC_PROXY_BUILD=OFF -DTBB_EXAMPLES=OFF
cmake --build threads -j "$jobs" --target install
cmake "${common[@]}" -S OpenSubdiv -B subdivision \
    -DNO_EXAMPLES=ON -DNO_TUTORIALS=ON -DNO_REGRESSION=ON -DNO_TESTS=ON -DNO_DOC=ON \
    -DNO_CUDA=ON -DNO_OPENCL=ON -DNO_OPENGL=ON -DNO_METAL=ON -DNO_GLFW=ON \
    -DNO_PTEX=ON -DNO_OMP=ON -DNO_TBB=ON -DNO_GLEW=ON
cmake --build subdivision -j "$jobs" --target install
cmake "${common[@]}" -S OpenUSD -B stage -DCMAKE_PROJECT_usd_INCLUDE="$plugins" -DCMAKE_PREFIX_PATH="$dest" \
    -DTBB_DIR="$dest/lib/cmake/TBB" -DCMAKE_CXX_FLAGS="-include $dest/include/tbb/version.h" \
    -DPXR_ENABLE_PYTHON_SUPPORT=OFF -DPXR_BUILD_USDVIEW=OFF \
    -DPXR_BUILD_TESTS=OFF -DPXR_BUILD_EXAMPLES=OFF -DPXR_BUILD_TUTORIALS=OFF \
    -DPXR_ENABLE_MATERIALX_SUPPORT=OFF -DPXR_ENABLE_GL_SUPPORT=OFF -DPXR_ENABLE_METAL_SUPPORT=OFF \
    -DPXR_BUILD_USD_TOOLS=OFF -DPXR_BUILD_USD_VALIDATION=OFF -DPXR_BUILD_EXEC=OFF \
    -DPXR_BUILD_IMAGEIO_PLUGIN=OFF -DPXR_ENABLE_PRECOMPILED_HEADERS=ON
cmake --build stage -j "$jobs" --target install
