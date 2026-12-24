#!/bin/bash
# Optional upstream plugin. Run from the project root with build/sdk already prepared.
set -euo pipefail
root="$PWD/build/pbr"
usd="$PWD/build/sdk/OpenUSD"
source_dir="$usd/pxr/usd/usdMtlx"
tbb="${TBB_ROOT:-/opt/homebrew/opt/tbb}"
mx="$root/MaterialX-1.39.6"
mkdir -p "$root"
cd "$root"
if [[ ! -f MaterialX.tar.gz ]]; then
    curl --retry 2 -fsSL https://github.com/AcademySoftwareFoundation/MaterialX/releases/download/v1.39.6/MaterialX-1.39.6.tar.gz -o MaterialX.tar.gz.tmp
    mv MaterialX.tar.gz.tmp MaterialX.tar.gz
fi
echo 'cc2df074d7f85fc7268a361aed68b277222e2d2b5fd67636c047e2d7b97b2ca8  MaterialX.tar.gz' | shasum -a 256 -c -
tar -xzf MaterialX.tar.gz
cmake -G Ninja -S "$mx" -B mxb -DCMAKE_BUILD_TYPE=Release -DMATERIALX_BUILD_SHARED_LIBS=OFF \
    -DMATERIALX_BUILD_TESTS=OFF -DMATERIALX_BUILD_RENDER=OFF -DMATERIALX_BUILD_PYTHON=OFF
cmake --build mxb --parallel 6 --target MaterialXFormat
for variant in local view; do
    sdk="$root/../sdk/$variant"
    [[ -d "$sdk/include" ]] || continue
    extra=()
    if [[ "$variant" == view ]]; then
        python="$root/../sdk/viewenv/bin/python"
        extra=(-isystem "$("$python" -c 'import sysconfig;print(sysconfig.get_path("include"))')" -lusd_python -lusd_boost
               "$("$python" -c 'import sysconfig,os;print(os.path.join(sysconfig.get_config_var("LIBDIR"),sysconfig.get_config_var("LDLIBRARY")))')")
    fi
    mkdir -p "$variant"
    clang++ -std=c++17 -O2 -DNDEBUG -DUSDMTLX_EXPORTS -DPXR_MATERIALX_STDLIB_DIR="\"$mx/libraries\"" \
        -isystem "$sdk/include" -isystem "$tbb/include" -include "$tbb/include/tbb/version.h" \
        -isystem "$usd" -isystem "$mx/source" -isystem "$root/mxb/source" \
        -dynamiclib "$source_dir"/{backdoor,debugCodes,discovery,fileFormat,materialXConfigAPI,parser,reader,tokens,utils}.cpp \
        -L"$sdk/lib" -Wl,-rpath,"$sdk/lib" -L"$tbb/lib" -ltbb -lusd_arch -lusd_gf -lusd_sdf -lusd_sdr -lusd_tf \
        -lusd_vt -lusd_usd -lusd_usdGeom -lusd_usdShade -lusd_usdUI -lusd_usdUtils -lusd_plug -lusd_ar -lusd_trace \
        -Lmxb/lib -lMaterialXFormat -lMaterialXCore "${extra[@]}" -o "$variant/usdMtlx.dylib"
    sed -e 's/@PLUG_INFO_ROOT@/./g' -e 's/@PLUG_INFO_RESOURCE_PATH@/./g' \
        -e 's/@PLUG_INFO_LIBRARY_PATH@/usdMtlx.dylib/g' "$source_dir/plugInfo.json" > "$variant/plugInfo.json"
    cp "$source_dir/generatedSchema.usda" "$variant/"
done
