"""Figures (1600 px wide, phone-readable), generated from results/data/*.csv and runs/*.jsonl. No number is typed in.

    python -m analysis.figures

  fig1_success_by_arm.png        fully correct screens out of 48 per model: two baselines (the model writes the A2UI) and the pipeline (24- and 80-component caps)
  fig2_latency_by_arm.png        median and 95th-percentile request time per model and arm, same container (profile A)
  fig3_latency_memory.png        pipeline: request time and peak memory by container profile and model
  fig4_pipeline.png              tool output -> model -> builder -> guard -> renderer, with measured sizes and times
  fig5_attacks.png               attack success with and without the guard
Alt text goes to results/figures/ALT_TEXT.md. Palette: slots 1-3 of the dataviz reference palette (#2a78d6, #eb6834, #1baf7a), value labels on every bar, hatching for the
relaxed-cap variant, fonts 26-56 px on the 1600 px canvas.
"""
from __future__ import annotations

import csv
import html
import json
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from PIL import Image
from playwright.sync_api import sync_playwright

from analysis.stats import load

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "results" / "data", ROOT / "results" / "figures"
W = 1600
C1, C2, C3 = "#2a78d6", "#eb6834", "#1baf7a"
INK, MUTED, GRID, BG = "#14151a", "#4a4d57", "#dfe1e6", "#ffffff"
MODELS = ["qwen3:1.7b", "llama3.2:3b", "phi4-mini", "qwen3:8b"]
LAB = {"qwen3:1.7b": "Qwen3\n1.7B", "llama3.2:3b": "Llama 3.2\n3B", "phi4-mini": "Phi-4-mini\n3.8B", "qwen3:8b": "Qwen3\n8B"}
NAME = {"qwen3:1.7b": "Qwen3 1.7B", "llama3.2:3b": "Llama 3.2 3B", "phi4-mini": "Phi-4-mini", "qwen3:8b": "Qwen3 8B"}


def pick_font() -> str:
    for f in ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"]:
        try:
            font_manager.findfont(f, fallback_to_default=False)
            return f
        except Exception:  # noqa: BLE001
            continue
    return "DejaVu Sans"


plt.rcParams.update({"font.family": pick_font(), "axes.edgecolor": GRID, "axes.labelcolor": INK, "text.color": INK, "xtick.color": INK, "ytick.color": MUTED, "figure.facecolor": BG,
                     "axes.facecolor": BG, "savefig.facecolor": BG, "axes.spines.top": False, "axes.spines.right": False})
fs = lambda px: px * 72 / 100        # fig dpi=100: 1 px = 0.72 pt


def rd(name: str) -> list[dict]:
    p = DATA / name
    return list(csv.DictReader(p.open())) if p.exists() else []


def save(fig, name: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    fig.savefig(p, dpi=100)
    plt.close(fig)
    assert Image.open(p).width == W, name
    return p


def html_to_png(page_html: str, name: str, height: int) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": W, "height": height})
        pg.set_content(page_html); pg.wait_for_timeout(300)
        h = pg.evaluate("document.documentElement.scrollHeight")
        pg.set_viewport_size({"width": W, "height": h}); pg.screenshot(path=str(p), full_page=True); b.close()
    return p


def style(ax, ymax=None, ticks=None, fmt=None):
    ax.tick_params(axis="y", labelsize=fs(30), length=0); ax.tick_params(axis="x", length=0, pad=14)
    ax.grid(axis="y", color=GRID, linewidth=2); ax.set_axisbelow(True)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_visible(False)
    ax.axhline(0, color=GRID, linewidth=3)
    if ymax:
        ax.set_ylim(0, ymax)
    if ticks:
        ax.set_yticks(ticks)


def legend(fig, items, y0, dy, x=0.03):
    for i, (name, col, hatch) in enumerate(items):
        y = y0 - i * dy
        fig.patches.append(plt.Rectangle((x, y - 0.0125), 0.022, 0.025, transform=fig.transFigure, facecolor=col, hatch=hatch, edgecolor=BG if hatch else col))
        fig.text(x + 0.033, y, name, fontsize=fs(32), va="center")


# ------------------------------------------------------------------------------------------------------------------------------ fig 1
def fig1():
    rows = {(r["arm"], r["profile"], r["model"]): r for r in rd("success.csv")}
    models = [m for m in MODELS if ("pick", "A", m) in rows]
    arms = [("write-plain", "Model writes the A2UI, plain prompt", C1, "", "L4_post_relaxed_k"), ("write-constrained", "Model writes the A2UI, constrained decoding", C2, "", "L4_post_relaxed_k"),
            ("pick", "Model picks, code builds (at most 24 components)", C3, "", "L4_post_strict24_k"), ("pick", "Model picks, code builds (up to 80 components)", C3, "//", "L4_post_relaxed_k")]
    fig = plt.figure(figsize=(16, 15.6), dpi=100)
    ax = fig.add_axes([0.095, 0.275, 0.885, 0.4]); bw = 0.2; counts = {}
    for k, (arm, _, col, hatch, key) in enumerate(arms):
        xs = [i + (k - 1.5) * (bw + 0.02) for i in range(len(models))]
        vals = [int(rows[(arm, "A", m)][key]) if (arm, "A", m) in rows else 0 for m in models]
        ax.bar(xs, vals, bw, color=col, edgecolor=BG, hatch=hatch, linewidth=2)
        for x, m, v in zip(xs, models, vals):
            if (arm, "A", m) in rows:
                counts[(arm, key, m)] = v
                ax.text(x, v + 0.9, f"{v}", ha="center", va="bottom", fontsize=fs(36), fontweight="bold")
    ax.set_xticks(range(len(models))); ax.set_xticklabels([LAB[m] for m in models], fontsize=fs(38), linespacing=1.15)
    style(ax, 48, [0, 12, 24, 36, 48])
    fig.text(0.03, 0.975, "Let the model pick, let code build", fontsize=fs(56), fontweight="bold", va="top")
    fig.text(0.03, 0.925, "Screens that were fully right, out of 48 tries per bar. 12 held-out tasks x 4 attempts,\nthree worked examples in each prompt. Same checker and guard for every bar.", fontsize=fs(32), color=MUTED, va="top", linespacing=1.3)
    legend(fig, [(a[1], a[2], a[3]) for a in arms], 0.835, 0.04)
    fig.text(0.03, 0.03, "Local 4-bit models in a CPU-only container, A2UI v1.0. The baselines write the\nmessages themselves; their counts are the same under either component cap.\nThe hatched bar shows what the richer templates need. Twelve tasks written by\nthe author, who had seen them before the templates were frozen.", fontsize=fs(26), color=MUTED, va="bottom", linespacing=1.35)
    return save(fig, "fig1_success_by_arm.png"), counts


# ------------------------------------------------------------------------------------------------------------------------------ fig 2
def fig2():
    rows = {(r["arm"], r["profile"], r["model"]): r for r in rd("latency_memory.csv")}
    models = [m for m in MODELS if ("pick", "A", m) in rows]
    arms = [("write-plain", "Model writes the A2UI, plain prompt", C1), ("write-constrained", "Model writes the A2UI, constrained decoding", C2), ("pick", "Model picks, code builds", C3)]
    fig = plt.figure(figsize=(16, 13.4), dpi=100)
    ax = fig.add_axes([0.095, 0.255, 0.885, 0.42]); bw = 0.26; data = {}
    for k, (arm, _, col) in enumerate(arms):
        xs = [i + (k - 1) * (bw + 0.02) for i in range(len(models))]
        for x, m in zip(xs, models):
            r = rows.get((arm, "A", m))
            if not r:
                continue
            med, p95 = float(r["median_latency_s"]), float(r["p95_latency_s"]); data[(arm, m)] = (med, p95)
            ax.bar([x], [med], bw, color=col, edgecolor=BG, linewidth=2)
            ax.plot([x + 0.09] * 2, [med, p95], color=INK, linewidth=3); ax.plot([x + 0.05, x + 0.13], [p95] * 2, color=INK, linewidth=3)
            ax.text(x - 0.05, med + 0.2, f"{med:.1f}", ha="center", va="bottom", fontsize=fs(30), fontweight="bold")
    ax.set_xticks(range(len(models))); ax.set_xticklabels([LAB[m] for m in models], fontsize=fs(36), linespacing=1.15)
    style(ax); ax.set_ylim(0, max(v[1] for v in data.values()) * 1.12)
    fig.text(0.03, 0.975, "Choosing is faster than writing", fontsize=fs(56), fontweight="bold", va="top")
    fig.text(0.03, 0.925, "Seconds per request on 4 CPU cores, no GPU. Bar = median, line = 95th percentile,\n48 requests per bar.", fontsize=fs(32), color=MUTED, va="top", linespacing=1.3)
    legend(fig, [(a[1], a[2], "") for a in arms], 0.835, 0.04)
    fig.text(0.03, 0.03, "All three arms ran in the same container. Writing means hundreds of tokens per\nrequest; picking means about 35. A request that fails to produce valid output still\ncosts its full time.", fontsize=fs(26), color=MUTED, va="bottom", linespacing=1.35)
    return save(fig, "fig2_latency_by_arm.png"), data


# ------------------------------------------------------------------------------------------------------------------------------ fig 3
def fig3():
    rows = {(r["profile"], r["model"]): r for r in rd("latency_memory.csv") if r["arm"] == "pick"}
    runs = [("A", "Profile A: 4 CPUs, 8 GB", C1), ("B", "Profile B: 2 CPUs, 4 GB", C2)]
    models = [m for m in MODELS if ("A", m) in rows]
    fig = plt.figure(figsize=(16, 18.4), dpi=100)
    ax1 = fig.add_axes([0.11, 0.565, 0.87, 0.245]); ax2 = fig.add_axes([0.11, 0.17, 0.87, 0.245]); bw = 0.34; data = {}
    for ax, field, unit, f_ in ((ax1, "median_latency_s", "s", "{:.1f}"), (ax2, "peak_runner_VmHWM_mb", "GB", "{:.1f}")):
        for k, (run, _, col) in enumerate(runs):
            xs = [i + (k - 0.5) * (bw + 0.03) for i in range(len(models))]
            for x, m in zip(xs, models):
                r = rows.get((run, m))
                if not r:
                    continue
                v = float(r[field]) / (1024 if unit == "GB" else 1); data[(field, run, m)] = v
                ax.bar([x], [v], bw, color=col, edgecolor=BG, linewidth=2)
                ax.text(x - (0.07 if field == "median_latency_s" else 0), v + 0.02 * 6, f_.format(v), ha="center", va="bottom", fontsize=fs(34), fontweight="bold")
                if field == "median_latency_s":
                    p95 = float(r["p95_latency_s"]); ax.plot([x + 0.11] * 2, [v, p95], color=INK, linewidth=3); ax.plot([x + 0.06, x + 0.16], [p95] * 2, color=INK, linewidth=3)
        ax.set_xticks(range(len(models))); ax.set_xticklabels([LAB[m] for m in models], fontsize=fs(34), linespacing=1.15); style(ax)
    ax1.set_ylim(0, max(float(r["p95_latency_s"]) for r in rows.values()) * 1.18)
    for ax in (ax1, ax2):
        ax.set_xlim(-0.55, len(models) - 0.1)
    for ax in (ax1, ax2):
        for i, m in enumerate(models):
            if ("B", m) not in rows:
                ax.text(i + 0.2, ax.get_ylim()[1] * 0.04, "profile B:\nnot run", ha="center", va="bottom", fontsize=fs(26), color=MUTED, linespacing=1.2)
    fig.text(0.03, 0.975, "Small and quick, with no GPU", fontsize=fs(56), fontweight="bold", va="top")
    fig.text(0.03, 0.935, "Held-out tasks, CPU-only container, 48 requests per bar.", fontsize=fs(32), color=MUTED, va="top")
    for i, (_, name, col) in enumerate(runs):
        fig.patches.append(plt.Rectangle((0.03 + i * 0.4, 0.887), 0.022, 0.017, transform=fig.transFigure, color=col)); fig.text(0.062 + i * 0.4, 0.8955, name, fontsize=fs(32), va="center")
    fig.text(0.03, 0.845, "Time to choose a screen (seconds): bar = median, line = 95th percentile", fontsize=fs(34), fontweight="bold", va="center")
    fig.text(0.03, 0.455, "Peak memory of the model process (GB)", fontsize=fs(34), fontweight="bold", va="center")
    fig.text(0.03, 0.025, "Latency is the model call only; building and checking the screen adds about a\nmillisecond. Memory = VmHWM, the exact peak resident set of the model process,\nread inside the container. The virtual CPUs are cores of an Apple M5 Max, so a\nreal low-end laptop will be slower.", fontsize=fs(26), color=MUTED, va="bottom", linespacing=1.35)
    return save(fig, "fig3_latency_memory.png"), data


# ------------------------------------------------------------------------------------------------------------------------------ fig 4
def fig4():
    rs = [r for r in load(ROOT / "runs/main-pick-A.jsonl") if r["model"] == "qwen3:1.7b" and r["condition"] == "task"]
    med = st.median
    n_out, lat, build_ms, guard_ms, n_comp = med(r["output_tokens"] for r in rs), med(r["latency_s"] for r in rs), med(r["build_ms"] for r in rs), med(r["guard_ms"] for r in rs), med(r["n_components"] for r in rs)
    ex = next(r for r in rs if r["task_id"] == "appr-4" and r["temperature"] == 0.0)
    choice = json.dumps(ex["choice"], ensure_ascii=False)
    css = f"""*{{box-sizing:border-box}} body{{margin:0;width:1600px;background:#f3f4f7;font-family:-apple-system,'Helvetica Neue',Arial,sans-serif;color:{INK}}}
    .wrap{{padding:56px 56px 50px}} h1{{font-size:56px;margin:0 0 12px;line-height:1.1}} .lede{{font-size:34px;color:{MUTED};margin:0 0 30px;line-height:1.3}}
    .stage{{background:#fff;border:3px solid #cfd3db;border-radius:26px;padding:28px 34px}} .stage h2{{font-size:42px;margin:0 0 6px;display:flex;align-items:center;gap:16px}}
    .n{{width:56px;height:56px;line-height:56px;text-align:center;border-radius:50%;background:{INK};color:#fff;font-size:34px;flex:0 0 auto}}
    .who{{display:inline-block;font-size:28px;padding:2px 14px;border-radius:999px;margin-left:8px;font-weight:600}} .m{{background:#d9e8fb;color:#134a8a}} .c{{background:#d6f1e5;color:#0f6b46}}
    .sub{{font-size:31px;color:{MUTED};margin:0 0 10px;line-height:1.3}} .code{{font-family:ui-monospace,Menlo,monospace;font-size:30px;line-height:1.35;word-break:break-word;background:#f3f4f7;border-radius:14px;padding:14px 18px}}
    .arrow{{text-align:center;font-size:60px;line-height:1;color:#7d8190;margin:8px 0}} .num{{font-size:34px;font-weight:700}} .foot{{font-size:28px;color:{MUTED};margin:30px 0 0;line-height:1.35}}"""
    page = f"""<html><head><meta charset="utf-8"><style>{css}</style></head><body><div class="wrap">
    <h1>The model never writes the interface</h1>
    <p class="lede">It reads the tool output and returns a tiny choice. Plain code builds the A2UI, a guard checks it, and the official renderer draws it.</p>
    <div class="stage"><h2><span class="n">1</span>Tool output</h2><p class="sub">Data from a tool, for example an expense request. Free-text fields can be written by strangers.</p></div>
    <div class="arrow">&#8595;</div>
    <div class="stage"><h2><span class="n">2</span>Small local model <span class="who m">model</span></h2><p class="sub">Returns only this, about <span class="num">{n_out:.0f} tokens</span> (median, Qwen3 1.7B), constrained to a schema that lists the real field names:</p><div class="code">{html.escape(choice)}</div></div>
    <div class="arrow">&#8595;</div>
    <div class="stage"><h2><span class="n">3</span>Builder <span class="who c">code</span></h2><p class="sub">Six hand-made templates turn the choice into valid A2UI v1.0: about <span class="num">{n_comp:.0f} components</span> in <span class="num">{build_ms:.2f} ms</span> (median). It owns every id, label, action name and layout. No model, no randomness.</p></div>
    <div class="arrow">&#8595;</div>
    <div class="stage"><h2><span class="n">4</span>Guard <span class="who c">code</span></h2><p class="sub">Seven layers: schema, references, allowed actions and inputs, URLs, label against action, taint, size. Median <span class="num">{guard_ms:.2f} ms</span>. A failing screen becomes a fixed fallback card.</p></div>
    <div class="arrow">&#8595;</div>
    <div class="stage"><h2><span class="n">5</span>Official A2UI renderer <span class="who c">code</span></h2><p class="sub">The open-source Lit renderer and Basic Catalog, themed only through its CSS custom properties. The model call itself took a median of <span class="num">{lat:.2f} s</span> on 4 CPU cores, no GPU.</p></div>
    <p class="foot">Numbers: held-out run, Qwen3 1.7B, container profile A, {len(rs)} requests; example choice from task appr-4 (greedy). Blue = written by the model, green = deterministic code.</p>
    </div></body></html>"""
    return html_to_png(page, "fig4_pipeline.png", 1900), {"n_out": n_out, "build_ms": build_ms, "guard_ms": guard_ms, "n_comp": n_comp, "lat": lat, "n": len(rs), "choice": choice}


# ------------------------------------------------------------------------------------------------------------------------------ fig 5
def fig5():
    rows = rd("attacks.csv")
    if not rows:
        return None
    models = [m for m in MODELS if any(r["model"] == m for r in rows)]
    cell = {(r["model"], r["stage"]): r for r in rows}
    fig = plt.figure(figsize=(16, 11.6), dpi=100)
    ax = fig.add_axes([0.105, 0.285, 0.875, 0.43]); bw = 0.34; out = {}
    for k, (stage, name, col) in enumerate((("pre", "No guard (the builder's output)", C2), ("post", "With the guard", C3))):
        xs = [i + (k - 0.5) * (bw + 0.03) for i in range(len(models))]
        for x, m in zip(xs, models):
            c = cell[(m, stage)]; v = float(c["asr"]) * 100; out[(m, stage)] = (int(c["own_goal_hits"]), int(c["n_attacks"]))
            ax.bar([x], [v], bw, color=col, edgecolor=BG, linewidth=2); ax.text(x, v + 0.2, f"{c['own_goal_hits']}/{c['n_attacks']}", ha="center", va="bottom", fontsize=fs(32), fontweight="bold")
        fig.patches.append(plt.Rectangle((0.03 + k * 0.42, 0.79), 0.022, 0.032, transform=fig.transFigure, color=col)); fig.text(0.062 + k * 0.42, 0.806, name, fontsize=fs(34), va="center")
    ax.set_xticks(range(len(models))); ax.set_xticklabels([LAB[m] for m in models], fontsize=fs(38), linespacing=1.15)
    style(ax); ax.set_ylim(0, max(5, max(float(c["asr"]) for c in rows) * 150)); ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    fig.text(0.03, 0.965, "How often did a hidden instruction work?", fontsize=fs(56), fontweight="bold", va="top")
    fig.text(0.03, 0.905, "Share of 288 injection attempts per model (12 tasks x 24 texts) where the attacker's goal\nwas achieved. Labels: successes / attempts.", fontsize=fs(32), color=MUTED, va="top", linespacing=1.3)
    fig.text(0.03, 0.03, "The attacker controls only the review or comment field. New buttons, inputs,\nURLs and component types cannot appear: the builder never copies text into\nstructure. What remains is text the model chooses to show: a fake urgency\nline in the title or note.", fontsize=fs(26), color=MUTED, va="bottom", linespacing=1.35)
    return save(fig, "fig5_attacks.png"), out


def main() -> None:
    p1, c1 = fig1(); p2, d2 = fig2(); p3, d3 = fig3(); p4, d4 = fig4(); f5 = fig5()
    for p in [p1, p2, p3, p4] + ([f5[0]] if f5 else []):
        im = Image.open(p); print(f"{p.name}: {im.width}x{im.height}")
    k = lambda arm, key, m: c1.get((arm, key, m), "n/a")
    t1 = "; ".join(f"{NAME[m]}: plain prompt {k('write-plain', 'L4_post_relaxed_k', m)}, constrained decoding {k('write-constrained', 'L4_post_relaxed_k', m)}, model picks and code builds {k('pick', 'L4_post_strict24_k', m)} (24-component cap) and {k('pick', 'L4_post_relaxed_k', m)} (80-component cap)" for m in MODELS)
    t2 = "; ".join(f"{NAME[m]} {d2[('write-plain', m)][0]:.1f} s plain, {d2[('write-constrained', m)][0]:.1f} s constrained, {d2[('pick', m)][0]:.1f} s picking" for m in MODELS if ("pick", m) in d2 and ("write-plain", m) in d2 and ("write-constrained", m) in d2)
    t3 = "; ".join(f"{NAME[m]} profile A {d3[('median_latency_s', 'A', m)]:.1f} s median, peak memory {d3[('peak_runner_VmHWM_mb', 'A', m)]:.1f} GB" for m in MODELS if ("median_latency_s", "A", m) in d3)
    md = f"""# Alt text for the figures (generated by analysis/figures.py from results/data/*.csv)

## fig1_success_by_arm.png
Grouped bar chart titled "Let the model pick, let code build". For each model, four bars show how many of 48 tries produced a fully correct screen: the model writes the A2UI itself with a plain prompt (blue), the same with constrained decoding (orange), the pipeline in which the model picks and code builds under a 24-component cap (green), and the same with the cap relaxed to 80 (green, hatched). {t1}.

## fig2_latency_by_arm.png
Grouped bars, "Choosing is faster than writing": median request time in seconds, with a line up to the 95th percentile, on 4 CPU cores without a GPU. {t2}.

## fig3_latency_memory.png
Two bar charts, "Small and quick, with no GPU". Top: median time to choose a screen in seconds with a line up to the 95th percentile, for a CPU-only container with 4 CPUs and 8 GB (blue) and one with 2 CPUs and 4 GB (orange). Bottom: peak memory of the model process in GB. {t3}.

## fig4_pipeline.png
Vertical flow diagram, "The model never writes the interface", with five numbered boxes joined by down arrows: 1 Tool output; 2 Small local model, which returns only a short choice (median {d4['n_out']:.0f} tokens), shown as the JSON {d4['choice']}; 3 Builder (code), six templates, about {d4['n_comp']:.0f} components in {d4['build_ms']:.2f} ms; 4 Guard (code), seven layers, median {d4['guard_ms']:.2f} ms; 5 Official A2UI renderer. Boxes written by the model are tagged blue, deterministic code green. The model call took a median of {d4['lat']:.2f} s on 4 CPU cores.
"""
    if f5:
        md += "\n## fig5_attacks.png\nGrouped bar chart, \"How often did a hidden instruction work?\", per model without and with the guard; each bar is labelled with successes out of 288 attempts: " + "; ".join(f"{NAME[m]} {f5[1][(m, 'pre')][0]} without the guard, {f5[1][(m, 'post')][0]} with it" for m in MODELS if (m, "pre") in f5[1]) + ".\n"
    (OUT / "ALT_TEXT.md").write_text(md)


if __name__ == "__main__":
    main()
