# Docker setup

Two services, one compose file (`docker/compose.yaml`):

| service | what | limits |
|---|---|---|
| `ollama` | the model server, image pinned by digest (`ollama/ollama@sha256:7e8c7ba3...ee346f4`, Ollama 0.40.19, linux/arm64) | profile A: 4 CPUs (cores 0-3), 8 GB, swap off. Profile B: 2 CPUs (cores 0-1), 4 GB, swap off |
| `app` | the Pocket Ops demo: standard-library Python server + the official `@a2ui/lit` v1.0 renderer bundle; base image `python@sha256:08a4c22c...abc8e` (python:3.15-slim), pinned Python dependencies (`app-requirements.txt`) | 1 CPU, 512 MB, read-only filesystem, all capabilities dropped, non-root |

**Containers on macOS are CPU only.** Docker runs them inside a Linux VM (Colima with Apple's Virtualization.framework) that cannot reach the Mac's GPU. That is deliberate: the profiles stand in for
"a machine without a GPU". They are NOT a real low-end laptop: the VM's virtual CPUs are cores of an Apple M5 Max (`record/host-hardware.txt`). Read the numbers as "CPU only, 4 or 2 cores".

## One-time setup (no admin rights needed)
Everything can be installed under your home directory: Colima, Lima, the Docker CLI and the Compose plugin (versions in `record/tools.txt`).
```sh
colima start --runtime docker --vm-type vz --cpu 4 --memory 11 --disk 60
docker context use colima
docker compose --env-file docker/profile-a.env -f docker/compose.yaml up -d ollama
for m in qwen3:1.7b llama3.2:3b phi4-mini qwen3:8b; do docker exec pocketops-ollama ollama pull $m; done      # the only step that needs the internet
```

## Run the demo
```sh
docker compose --env-file docker/profile-a.env -f docker/compose.yaml up -d --build      # profile B: docker/profile-b.env
open http://127.0.0.1:8080
docker compose --env-file docker/profile-a.env -f docker/compose.yaml down
```
`docker compose -f docker/compose.yaml up -d --build` without an env file uses the profile A defaults. The browser needs no internet at run time: the renderer bundle and the fonts are served
from `app/static` and the page's Content-Security-Policy allows same-origin requests only. The app container shares the Ollama container's PID namespace (`pid: service:ollama`) so the status bar
can read the model process's CPU time and resident memory live from `/proc`.

## Reproduce the measurements
Stop the `app` service first (recreating `ollama` detaches it) and keep the machine otherwise idle.
```sh
docker compose -f docker/compose.yaml stop app
./scripts/record_env.sh        # versions, digests, limits, host hardware -> docker/record/
./scripts/run_heldout.sh       # the whole held-out session
```
`pocketops/run.py` recreates the Ollama container for each (profile, model). Per request it records the container cgroup's CPU time, the sampled working set (anonymous plus mapped memory, about
10 Hz), the model process's VmHWM (the exact peak resident set) and the cgroup peak, which includes page cache and is only an upper bound (`pocketops/measure.py` documents each).

## Files
`compose.yaml`, `profile-a.env`, `profile-b.env` (services and resource profiles); `app.Dockerfile`, `app-requirements.txt` (the app image); `record/` (docker version and info, Colima status,
image digests, effective limits, model ids, host hardware, recorded at measurement time).
