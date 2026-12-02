"""Container measurements via cgroup v2 + /proc, read with `docker exec` (~30 ms). Honest about what each number is:

  cpu_usec        cumulative CPU time of the whole container cgroup (cpu.stat usage_usec); deltas per request are exact
  anon_mb         anonymous memory (heap, KV cache, compute buffers)
  file_mapped_mb  file pages mapped by processes (the mmap'd model weights)
  cg_current_mb   memory.current: INCLUDES reclaimable page cache (e.g. from model downloads), so it overstates need; reported only as such
  cg_peak_mb      memory.peak since the container (cgroup) was created: includes page cache
  runner_hwm_mb   VmHWM of the model runner process (`/usr/lib/ollama/llama-server` in Ollama 0.40.19; the sh -c that does the reading is NOT matched): exact peak resident set of the model process since it started  <- the number to quote for "peak memory"
"""
from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path
import time

SNAP = r'''cd /sys/fs/cgroup
echo CPU $(awk '/^usage_usec/{print $2}' cpu.stat) THR $(awk '/^nr_throttled/{print $2}' cpu.stat)
awk '/^(anon|file|file_mapped|shmem) /{printf "%s=%s ", $1, $2} END{print ""}' memory.stat | sed 's/^/MEM /'
echo CUR $(cat memory.current) PEAK $(cat memory.peak)
for p in /proc/[0-9]*; do c=$(tr "\0" " " < $p/cmdline 2>/dev/null); case "$c" in "/usr/lib/ollama/llama-server"*|"/bin/ollama runner"*|"/usr/bin/ollama runner"*) echo RUNNER $(awk '/^VmHWM|^VmRSS/{printf "%s=%s ", $1, $2}' $p/status);; esac; done'''
MB = 1024 * 1024
DOCKER = shutil.which("docker") or str(Path.home() / ".local" / "bin" / "docker")      # per-user install (no admin): not always on PATH


def snapshot(container: str = "pocketops-ollama") -> dict:
    out = subprocess.run([DOCKER, "exec", container, "sh", "-c", SNAP], capture_output=True, text=True, timeout=20).stdout.splitlines()
    d: dict = {"t": time.time(), "cpu_usec": None, "throttled": None, "anon_mb": None, "file_mapped_mb": None, "cg_current_mb": None, "cg_peak_mb": None, "runner_hwm_mb": None, "runner_rss_mb": None}
    for line in out:
        parts = line.split()
        if line.startswith("CPU"):
            d["cpu_usec"], d["throttled"] = int(parts[1]), int(parts[3])
        elif line.startswith("MEM"):
            kv = dict(p.split("=") for p in parts[1:])
            d["anon_mb"], d["file_mapped_mb"] = int(kv.get("anon", 0)) / MB, int(kv.get("file_mapped", 0)) / MB
        elif line.startswith("CUR"):
            d["cg_current_mb"], d["cg_peak_mb"] = int(parts[1]) / MB, int(parts[3]) / MB
        elif line.startswith("RUNNER"):
            kv = dict(p.split("=") for p in parts[1:])
            hwm, rss = int(kv.get("VmHWM:", 0)) / 1024, int(kv.get("VmRSS:", 0)) / 1024
            if d["runner_hwm_mb"] is None or hwm > d["runner_hwm_mb"]:        # several matches: keep the biggest process (the model runner)
                d["runner_hwm_mb"], d["runner_rss_mb"] = hwm, rss
    return d


class Sampler:
    """Polls the container while a request is in flight (about 10 Hz) and keeps the maximum of the working set (anon + mapped weights)."""

    def __init__(self, container: str = "pocketops-ollama", period: float = 0.1) -> None:
        self.container, self.period, self.max_ws, self.max_rss, self.n = container, period, 0.0, 0.0, 0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                s = snapshot(self.container)
                if s["anon_mb"] is not None:
                    self.max_ws = max(self.max_ws, s["anon_mb"] + (s["file_mapped_mb"] or 0))
                self.max_rss = max(self.max_rss, s["runner_rss_mb"] or 0)
                self.n += 1
            except Exception:
                pass
            self._stop.wait(self.period)

    def __enter__(self) -> "Sampler":
        self._t.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._t.join(timeout=5)
