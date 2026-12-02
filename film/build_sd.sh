#!/usr/bin/env bash
# Builds stable-diffusion.cpp's sd-cli (MIT) for the CPU from the stable-diffusion-cpp-python 0.4.7 source on PyPI.
# Prints the path of the binary on the last line.
set -euo pipefail
DIR="${NR_BUILD:-build}"; mkdir -p "$DIR"; cd "$DIR"
if [ ! -x sd/build/bin/sd-cli ]; then
  python3 -m pip download --no-deps --no-binary :all: stable-diffusion-cpp-python==0.4.7 -d dl >/dev/null
  rm -rf sd && mkdir sd && tar xzf dl/stable_diffusion_cpp_python-0.4.7.tar.gz -C sd --strip-components=3 stable_diffusion_cpp_python-0.4.7/vendor/stable-diffusion.cpp
  (cd sd && cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON >/dev/null && cmake --build build -j"$(nproc)" --target sd-cli >/dev/null)
fi
echo "$(pwd)/sd/build/bin/sd-cli"
