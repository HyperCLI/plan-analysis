#!/usr/bin/env python3
"""Multi-provider API pricing vs node cost, with gnuplot charts.

Usage:
    python3 pricing.py                     # both models, default workloads
    python3 pricing.py glm53                # one model family
    python3 pricing.py --hit 0.90 --out 1e6  # custom workload
    python3 pricing.py --markup 0.25         # node resale markup

Writes tables to stdout and PNG charts + .dat files to this directory.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
DATA = json.loads((HERE / "providers.json").read_text())

# ── workload ────────────────────────────────────────────────────────────
def workload(model, args):
    if args.get("hit") is not None and args.get("out") is not None:
        return (args.get("input") or 145e6, args["hit"], args["out"]), "custom"
    w = DATA["workloads"]["glm53_agent" if model == "glm53" else "kimi_agent"]
    return (w["input_per_hr"], w["cache_hit_rate"], w["output_per_hr"]), "agent"

def api_cost_per_hour(p, in_hr, hit, out_hr):
    fresh = in_hr * (1 - hit)
    return fresh / 1e6 * p["in"] + in_hr * hit / 1e6 * p["cache"] + out_hr / 1e6 * p["out"]

def model_of_argv():
    args = sys.argv[1:]
    model = "both"
    for a in args:
        if not a.startswith("-") and a in ("glm53", "kimi_k31_pro"):
            model = a
    return model, args

def parse_flags(argv):
    flags = {"hit": None, "out": None, "input": None, "markup": 0.0}
    i = 0
    while i < len(argv):
        if argv[i] in ("--hit", "--out", "--input", "--markup"):
            flags[argv[i][2:]] = float(argv[i + 1]); i += 2
        else:
            i += 1
    return flags

def analyze(model, flags):
    (in_hr, hit, out_hr), wl_name = workload(model, flags)
    provs = DATA["providers"][model]
    node_key = "se_b200_dcp2" if model == "glm53" else "or_b300_kimi"
    node = DATA["nodes"][node_key]["price_per_hr"] * (1 + flags["markup"])

    rows = []
    for name, p in provs.items():
        if name.startswith("_"): continue
        rows.append((name, api_cost_per_hour(p, in_hr, hit, out_hr)))
    rows.sort(key=lambda r: r[1])

    # break-even hit rate where the cheapest big provider ties the node
    pe = provs.get("Z.ai direct") if model == "glm53" else provs.get("Moonshot AI (direct)")
    pin, pc, pout = pe["in"], pe["cache"], pe["out"]
    be = (in_hr / 1e6 * pin + out_hr / 1e6 * pout - node) / (in_hr / 1e6 * (pin - pc))

    return dict(model=model, wl=(in_hr, hit, out_hr), wl_name=wl_name,
                rows=rows, node=node, node_key=node_key,
                official=pe, breakeven=be, markup=flags["markup"])

def chart(model, a):
    tag = f"{a['model']}_{a['wl_name']}"
    provs = DATA["providers"][model]
    pe = a["official"]
    in_hr, hit, out_hr = a["wl"]

    # 1) cost-vs-hit-rate sweep for the official provider + a couple of tiers
    sweep = HERE / f"{tag}_sweep.dat"
    with sweep.open("w") as f:
        f.write("# hit  official  cheap  mid  node\n")
        cheap = min((p for n, p in provs.items() if not n.startswith("_")), key=lambda p: p["in"])
        mids = [p for n, p in provs.items() if not n.startswith("_")]
        mids.sort(key=lambda p: p["in"]); mid = mids[len(mids)//2]
        for h_ in range(0, 101, 2):
            h = h_ / 100
            f.write(f"{h:.2f} {api_cost_per_hour(pe,in_hr,h,out_hr):.2f} "
                    f"{api_cost_per_hour(cheap,in_hr,h,out_hr):.2f} "
                    f"{api_cost_per_hour(mid,in_hr,h,out_hr):.2f} {a['node']:.2f}\n")

    # 2) ranked bar chart at the actual hit rate
    bars = HERE / f"{tag}_bars.dat"
    with bars.open("w") as f:
        f.write("# provider  cost  is_node\n")
        for name, cost in a["rows"]:
            f.write(f'"{name}" {cost:.2f} 0\n')
        f.write(f'"OUR NODE {a["node_key"]}" {a["node"]:.2f} 1\n')

    # gnuplot sweep chart
    gp = HERE / f"{tag}_sweep.gp"
    gp.write_text(f"""set terminal pngcairo size 1000,600 enhanced
set output '{tag}_sweep.png'
set title '{model}: API cost vs their cache hit rate — {in_hr/1e6:.0f}M in/hr, {out_hr/1e3:.0f}K out/hr'
set xlabel 'API provider cache hit rate'
set ylabel '$/hr'
set grid
set key left top
plot '{sweep.name}' using 1:2 with lines lw 2 title 'official API ({pe["in"]}/{pe["cache"]}/{pe["out"]})', \\
     '{sweep.name}' using 1:3 with lines lw 1 dt 2 title 'cheapest reseller', \\
     '{sweep.name}' using 1:4 with lines lw 1 dt 3 title 'median reseller', \\
     '{sweep.name}' using 1:5 with lines lw 3 lc rgb 'red' title 'our node ({a["node"]:.2f}/hr)'
""")
    subprocess.run(["gnuplot", str(gp)], check=True)

    # gnuplot bar chart
    gp2 = HERE / f"{tag}_bars.gp"
    gp2.write_text(f"""set terminal pngcairo size 1100,{max(500, 22*len(a['rows'])*11)} enhanced
set output '{tag}_bars.png'
set title '{model}: $/hr at {hit*100:.0f}% cache hit — {in_hr/1e6:.0f}M in/hr, {out_hr/1e3:.0f}K out/hr'
set style data histograms
set style fill solid border -1
set xtics rotate by -45
set ylabel '$/hr'
set grid y
plot '{bars.name}' using 2:xtic(1) lc variable
""")
    subprocess.run(["gnuplot", str(gp2)], check=True)
    return sweep, bars

def report(a):
    in_hr, hit, out_hr = a["wl"]
    print(f"\n=== {a['model']} — workload: {in_hr/1e6:.0f}M in/hr @ {hit*100:.0f}% hit, {out_hr/1e3:.0f}K out/hr ({a['wl_name']}) ===")
    print(f"our node ({a['node_key']}{' +' + str(int(a['markup']*100)) + '%' if a['markup'] else ''}): ${a['node']:.2f}/hr")
    print(f"break-even hit rate vs official API: {a['breakeven']*100:.1f}%")
    print(f"{'provider':<24} {'$/hr':>9} {'vs node':>8} {'$    /1M out':>12}")
    for name, cost in a["rows"]:
        print(f"{name:<24} {cost:>9.2f} {cost/a['node']:>7.2f}x {cost/(out_hr/1e6):>12.2f}")
    print(f"{'>>> OUR NODE <<<':<24} {a['node']:>9.2f} {'1.00':>7}x {a['node']/(out_hr/1e6):>12.2f}")

if __name__ == "__main__":
    model, argv = model_of_argv()
    flags = parse_flags(argv)
    models = [model] if model != "both" else ["glm53", "kimi_k31_pro"]
    for m in models:
        a = analyze(m, flags)
        report(a)
        s, b = chart(m, a)
        print(f"charts: {s.with_suffix('.png')}  {b.with_suffix('.png')}")
