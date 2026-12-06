#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: $0 {standard-4mb|owner-secure-4mb|standard-touch-4mb|owner-secure-touch-4mb}"
    echo "Requires activated ESP-IDF 5.5.x. Builds only; never flashes a board."
    exit 0
fi
case ${1:-standard-4mb} in
    standard-4mb) profile=standard-4mb; defaults='sdkconfig.defaults;sdkconfig.4mb' ;;
    owner-secure-4mb)
        profile=owner-secure-4mb
        defaults='sdkconfig.defaults;sdkconfig.4mb;config/esp32/sdkconfig.owner-secure-4mb.defaults'
        ;;
    standard-touch-4mb)
        profile=standard-touch-4mb
        defaults='sdkconfig.defaults;sdkconfig.4mb;config/esp32/sdkconfig.touch-gpio12.defaults'
        ;;
    owner-secure-touch-4mb)
        profile=owner-secure-touch-4mb
        defaults='sdkconfig.defaults;sdkconfig.4mb;config/esp32/sdkconfig.owner-secure-4mb.defaults;config/esp32/sdkconfig.touch-gpio12.defaults'
        ;;
    *) echo "Unknown build configuration. Use --help." >&2; exit 2 ;;
esac
if ! command -v idf.py >/dev/null; then
    echo "Activate ESP-IDF 5.5.x with its export.sh first." >&2
    exit 2
fi
version=$(idf.py --version)
if [[ ! $version =~ ESP-IDF\ v5\.5([.[:space:]-]|$) ]]; then
    echo "This configuration was tested with ESP-IDF 5.5.x; activate that toolchain." >&2
    exit 2
fi
repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd -- "$repo_root"
build_dir="$repo_root/build/$profile"
mkdir -p -- "$build_dir"
idf.py -B "$build_dir" -D "SDKCONFIG=$build_dir/sdkconfig.generated" \
    -D "SDKCONFIG_DEFAULTS=$defaults" -D IDF_TARGET=esp32s3 \
    -D LIBREFIDO_PROFILE=standard reconfigure
cmake --build "$build_dir" --parallel "${BUILD_JOBS:-4}"
echo "Build complete in build/$profile. Nothing was flashed or provisioned."
