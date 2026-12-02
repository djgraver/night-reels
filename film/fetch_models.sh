#!/usr/bin/env bash
# Downloads the free models the film maker uses (about 8.4 GB) into $NR_MODELS (default ./models):
#   Z-Image-Turbo (Apache-2.0) picture model, its FLUX VAE and Qwen3-4B text encoder, from Docker Hub's official
#   ai/z-image-turbo model artifact, plus MiDaS small (MIT) for depth, from its GitHub release.
set -euo pipefail
DIR="${NR_MODELS:-models}"; mkdir -p "$DIR"; cd "$DIR"
n=ai/z-image-turbo
T=$(curl -fsS "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$n:pull" | python3 -c "import json,sys;print(json.load(sys.stdin)['token'])")
get(){ [ -s "$2" ] && { echo "have $2"; return; }; curl -fsSL --retry 4 -H "Authorization: Bearer $T" -o "$2.part" "https://registry-1.docker.io/v2/$n/blobs/$1" && mv "$2.part" "$2" && echo "got $2"; }
get sha256:f5b59a26851551b67ae1fe58d32e76486e1e812def4696a4bea97f16604d40a3 vae.safetensors
get sha256:4ab6bceb1f0b82c9e725f123848018eac662a6fc1d467c019e13e701afb7b55c z-image-turbo-Q4_K_M.gguf
get sha256:eed555233267a33c7e8ee31682762cc7751b3f6d224039086e0e846f05fffa5d Qwen3-4B-Q8_0.gguf
[ -s midas_small.onnx ] || curl -fsSL --retry 4 -o midas_small.onnx https://github.com/isl-org/MiDaS/releases/download/v2_1/model-small.onnx
echo "models ready in $(pwd)"
