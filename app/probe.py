"""Live readings of the Ollama container, for the status bar. Nothing here is estimated: each value is read from the kernel.

mode "proc":   the app container shares the PID namespace of the Ollama container (compose `pid: service:ollama`), so /proc/<pid>/stat and /status of the
               model runner process (llama-server) are readable. cpu_s = utime+stime of the runner; rss/hwm = VmRSS/VmHWM of the runner.
mode "docker": development on the host: `docker exec` into the container and read the cgroup (pocketops.measure.snapshot): cpu_s = cgroup usage_usec.
mode "none":   no probe (status bar then says "not measured").
"""
from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path


def _proc_runner() -> dict | None:
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cmd = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if cmd.startswith(("/usr/lib/ollama/llama-server", "/bin/ollama runner", "/usr/bin/ollama runner")):
            st = {}
            for line in (p / "status").read_text().splitlines():
                if line.startswith(("VmRSS", "VmHWM")):
                    k, v = line.split(":")
                    st[k] = int(v.split()[0]) / 1024
            f = (p / "stat").read_text().rsplit(")", 1)[1].split()
            hz = os.sysconf("SC_CLK_TCK")
            return {"cpu_s": (int(f[11]) + int(f[12])) / hz, "rss_mb": st.get("VmRSS"), "hwm_mb": st.get("VmHWM")}
    return None


class Probe:
    def __init__(self, mode: str = "none", container: str = "pocketops-ollama") -> None:
        self.mode, self.container = mode, container

    def read(self) -> dict | None:
        try:
            if self.mode == "proc":
                return _proc_runner()
            if self.mode == "docker":
                from pocketops.measure import snapshot
                s = snapshot(self.container)
                return {"cpu_s": (s["cpu_usec"] or 0) / 1e6, "rss_mb": s["runner_rss_mb"], "hwm_mb": s["runner_hwm_mb"]}
        except Exception:
            return None
        return None

    def limits(self) -> dict:
        cpus, mem = os.environ.get("APP_LIMIT_CPUS"), os.environ.get("APP_LIMIT_MEM")
        if (not cpus or not mem) and self.mode == "docker":
            try:
                from pocketops.measure import DOCKER
                out = subprocess.run([DOCKER, "inspect", self.container, "--format", "{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}}"], capture_output=True, text=True, timeout=10).stdout.split()
                cpus, mem = str(int(out[0]) / 1e9).rstrip("0").rstrip("."), f"{int(out[1]) / 2**30:.0f} GB"
            except Exception:
                pass
        return {"cpus": cpus, "mem": mem, "swap": "off"}


class Peak:
    """Samples the probe while a request is in flight; keeps the maximum RSS seen and the CPU-time delta."""

    def __init__(self, probe: Probe, period: float = 0.2) -> None:
        self.probe, self.period, self.max_rss, self.start, self.end = probe, period, 0.0, None, None
        self._stop, self._t = threading.Event(), None

    def __enter__(self) -> "Peak":
        self.start = self.probe.read()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def _run(self) -> None:
        while not self._stop.is_set():
            r = self.probe.read()
            if r and r.get("rss_mb"):
                self.max_rss = max(self.max_rss, r["rss_mb"])
            self._stop.wait(self.period)

    def __exit__(self, *a) -> None:
        self._stop.set()
        self._t.join(timeout=3)
        self.end = self.probe.read()

    def result(self) -> dict:
        if not (self.start and self.end):
            return {"measured": False}
        return {"measured": True, "cpu_s": round(self.end["cpu_s"] - self.start["cpu_s"], 3), "peak_rss_mb": round(max(self.max_rss, self.end.get("rss_mb") or 0), 1),
                "runner_hwm_mb": round(self.end.get("hwm_mb") or 0, 1)}
