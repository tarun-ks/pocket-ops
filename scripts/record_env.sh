#!/bin/sh
# Record the container and host environment of a measurement session (no secrets): tool versions, VM info, image digests, effective limits, model ids, host hardware.
set -e
cd "$(dirname "$0")/../docker/record"
export PATH="$PATH:$HOME/.local/bin"
{ docker --version; docker version; } > docker-version.txt 2>&1
docker info 2>&1 | grep -v -i "name:\|hostname" | sed "s#$HOME#\$HOME#g" > docker-info.txt || true
{ colima version; colima list; limactl --version; docker compose version; uv --version; } > tools.txt 2>&1 || true
docker image ls --digests --format '{{.Repository}}:{{.Tag}} {{.Digest}} {{.ID}} {{.Size}}' | grep -E '^(ollama/ollama|python:3.15-slim|pocketops-app)' > image-digests.txt
docker inspect pocketops-ollama --format 'cpus(nano)={{.HostConfig.NanoCpus}} cpuset={{.HostConfig.CpusetCpus}} mem={{.HostConfig.Memory}} memswap={{.HostConfig.MemorySwap}} image={{.Image}}' > ollama-limits.txt 2>&1 || true
docker exec pocketops-ollama ollama --version > ollama-version.txt 2>&1 || true
docker exec pocketops-ollama ollama list > ollama-models.txt 2>&1 || true
{ sysctl -n machdep.cpu.brand_string; echo "logical cpus: $(sysctl -n hw.ncpu)"; echo "memory bytes: $(sysctl -n hw.memsize)"; sw_vers; } > host-hardware.txt 2>&1
{ node --version; npm --version; python3 --version; ~/.local/node-v26.14.0/bin/node --version 2>/dev/null; } > runtimes.txt 2>&1 || true
sed -i.bak "s#$HOME#\$HOME#g" *.txt && rm -f *.bak
date -u +%Y-%m-%dT%H:%M:%SZ > recorded-at.txt
echo recorded
