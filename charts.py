"""Matplotlib rendering for the plan-analysis charts.

Pure Python, no external plotting binary. Every chart marks the UNDERWATER
region (we pay more than the alternative) with a shaded fill and a label.
Functions take already-computed arrays so the data logic stays in the
calling scripts.
"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

PCT = PercentFormatter(xmax=1, decimals=0)

plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "figure.dpi": 110})

RED, ORANGE, BLUE, PURPLE, BLACK = "#c0392b", "#d35400", "#1f4fd8", "#7d3c98", "#111111"


def _underwater_label(ax, y=0.92, text="UNDERWATER"):
    ax.text(0.02, y, text, transform=ax.transAxes, color=RED, fontsize=9, fontweight="bold")


def plan_vs_openrouter(path, plans, hit, days):
    """plans: list of dict(name, price, usage[], official[], cheapest[], median[], serving[])."""
    fig, axes = plt.subplots(len(plans), 1, figsize=(10, 8.6), sharex=True)
    fig.suptitle(f"HyperCLI Solo/Team (glm53-flash): token cost vs plan price at {hit*100:.0f}% cache hit, {days}-day month")
    for ax, p in zip(axes, plans):
        u = np.asarray(p["usage"]); s = np.asarray(p["serving"]); price = p["price"]
        ax.axhline(price, color=RED, lw=2, label=f"{p['name']} plan ${price}")
        ax.fill_between(u, price, s, where=s > price, color=RED, alpha=0.35, interpolate=True)
        ax.plot(u, p["official"], color=BLUE, lw=2, label="official Z.ai API")
        ax.plot(u, p["cheapest"], color=ORANGE, lw=2, ls="--", label="cheapest OR endpoint")
        ax.plot(u, p["median"], color=PURPLE, lw=1.8, ls=":", label="median OR endpoint")
        ax.plot(u, s, color=BLACK, lw=2.8, label=f"our serving cost ({p['name']} TPD)")
        ax.set_xlim(0, 1.3); ax.set_ylim(0, None)
        ax.set_ylabel("USD per month"); ax.grid(alpha=0.3)
        ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
        _underwater_label(ax, text="UNDERWATER: serving cost above plan price")
    axes[-1].xaxis.set_major_formatter(PCT)
    axes[-1].set_xlabel("percent of plan TPD used per day")
    fig.tight_layout(rect=(0, 0, 0.78, 0.97))
    fig.savefig(path); plt.close(fig)


def node_hitrate(path, title, hit, node_price, curves, ymax, measured_hit, breakeven):
    """curves: dict(key -> (label, color, linestyle, values[]))."""
    fig, ax = plt.subplots(figsize=(11, 6.2))
    fig.suptitle(title, x=0.5, fontsize=11)
    ax.axhline(node_price, color=BLACK, lw=3, label=f"our node ${node_price:.2f}/hr")
    fills = {"cheapest": RED, "median": ORANGE}
    for key, color in fills.items():
        v = np.asarray(curves[key][3])
        ax.fill_between(hit, np.minimum(v, node_price), node_price, where=v < node_price, color=color, alpha=0.45, interpolate=True)
    for key, (label, color, ls, v) in curves.items():
        ax.plot(hit, v, color=color, lw=2.2 if key != "median" else 1.8, ls=ls, label=label)
    ax.axvline(measured_hit, color=ORANGE, lw=2)
    ax.text(measured_hit - 0.02, 0.93, f"our measured hit rate {measured_hit*100:.0f}%", transform=ax.get_xaxis_transform(), ha="right", color="#a04000")
    _underwater_label(ax, y=0.80, text="UNDERWATER: provider cheaper than our node")
    ax.set_xlim(0, 1); ax.set_ylim(0, ymax)
    ax.xaxis.set_major_formatter(PCT)
    ax.set_xlabel("API provider cache hit rate")
    ax.set_ylabel("USD per hour for our measured workload\n(145M in/hr, 748K out/hr)")
    ax.grid(alpha=0.3)
    ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
    fig.subplots_adjust(left=0.09, right=0.66, top=0.9, bottom=0.11)
    fig.savefig(path); plt.close(fig)


def node_utilization(path, title, node_price, util, ours, api, labels, util_be):
    """api: dict(key -> $/1M); labels: dict(key -> provider name); util_be: dict(key -> fraction)."""
    fig, ax = plt.subplots(figsize=(11, 6.2))
    fig.suptitle(title, x=0.5, fontsize=11)
    off = api["official"]
    ax.fill_between(util, np.maximum(ours, off), off, where=ours > off, color=RED, alpha=0.3, interpolate=True)
    ax.plot(util, ours, color=BLACK, lw=3, label=f"our node at ${node_price:.2f}/hr")
    styles = {"official": (BLUE, "-"), "cheapest": (ORANGE, "--"), "median": (PURPLE, ":")}
    for k in ("official", "cheapest", "median"):
        v = api[k]; c, ls = styles[k]
        ax.axhline(v, color=c, lw=2, ls=ls, label=f"{k} {labels[k]}: ${v:.3f}/1M")
    def ube(k):
        v = util_be[k]
        return f"{v*100:.0f}% utilization" if v <= 1 else f"impossible ({v*100:.0f}% needed)"
    ax.axvline(min(util_be["official"], 1.0), color=BLUE, lw=2)
    ax.text(0.03, 0.92, f"UNDERWATER vs official API: {ube('official')} to match", transform=ax.transAxes, color=RED, fontweight="bold")
    ax.text(0.03, 0.855, f"vs cheapest {labels['cheapest']}: {ube('cheapest')}", transform=ax.transAxes, color="#a04000")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1.2)
    ax.xaxis.set_major_formatter(PCT)
    ax.set_xlabel("node utilization (percent of measured 145.75M tok/hr capacity)")
    ax.set_ylabel("USD per 1M blended tokens")
    ax.grid(alpha=0.3)
    ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
    fig.subplots_adjust(left=0.09, right=0.66, top=0.9, bottom=0.11)
    fig.savefig(path); plt.close(fig)
