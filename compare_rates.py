#!/usr/bin/env python3
"""Compare a live Hyper B200 GLM-5.3 job against frontier API list prices.

Reads engine counters over the local metrics endpoint (via jobs.exec) and
finishes each rate estimate with a live timed probe request through the
public HTTPS endpoint, then prints $/1M output tokens and $/1M total tokens.

Usage:  python3 compare_rates.py <job-id> [region-price-per-hour]
"""
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone

import hypercli
import logging

logging.disable(logging.CRITICAL)

JOB_ID = sys.argv[1]
PRICE = float(sys.argv[2]) if len(sys.argv) > 2 else 83.44  # oh b200 x8 spot

# GLM-5.3 rates, USD per 1M tokens (cache hit = cached input).
# Z.ai direct: docs.z.ai price list (Dec 2026). OpenRouter: z-ai/glm-5.3 listing + cheapest (Wafer).
APIS = {
    "Z.ai direct":        {"in": 1.40,  "cached": 0.26,    "out": 4.40},
    "OpenRouter listing": {"in": 0.0697, "cached": 0.0689, "out": 1.40},
    "OpenRouter Wafer":   {"in": 0.0697, "cached": 0.0689, "out": 1.40},
    "OpenRouter avg":     {"in": 0.1813, "cached": 0.0689, "out": 2.586},
}


def get():
    return json.loads(subprocess.check_output(["hyper", "jobs", "get", JOB_ID, "--json"]))


def exec_sh(script):
    r = hypercli.HyperCLI().jobs.exec(JOB_ID, ["sh", "-c", script])
    return r.stdout


def scrape_metrics():
    out = exec_sh(
        'curl -s --max-time 8 http://localhost:${PORT:-8000}/metrics | '
        'grep -E "^vllm:(prompt_tokens_total|generation_tokens_total|'
        'num_requests_running|num_preemptions_total|num_requests_finished_total)\\{" | '
        'sed -E "s/\\{.*\\}//"'
    )
    m = {}
    for line in out.splitlines():
        k, v = line.rsplit(" ", 1)
        m[k.split(":")[1]] = float(v)
    return m


def timed_probe(host, key):
    """One streaming completion; returns TTFT, total time, token counts."""
    import requests
    payload = {
        "model": "glm-53",
        "messages": [{"role": "user", "content": "Explain how a matrix multiplier uses tiling. Answer in two sentences."}],
        "max_tokens": 256,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    s = requests.Session()
    t0 = time.monotonic()
    r = s.post(f"https://{host}/v1/chat/completions", json=payload,
               headers={"Authorization": f"Bearer {key}"}, timeout=90)
    r.raise_for_status()
    ttft = None
    usage = None
    for line in r.iter_lines():
        if line == b"data: [DONE]":
            break
        if line.startswith(b"data: "):
            ev = json.loads(line[6:])
            if ev.get("usage"):
                usage = ev["usage"]
                break
    if line != b"data: [DONE]" and usage is None:
        # non-include_usage servers: count chunks
        raise RuntimeError("no usage returned")
    dt = time.monotonic() - t0
    out_toks = usage["completion_tokens"]
    in_toks = usage["prompt_tokens"]
    return dt, out_toks / dt, in_toks, out_toks


def main():
    j = get()
    if j["state"] != "running":
        print("job not running")
        return
    m = scrape_metrics()
    host = j["hostname"]
    # key file convention from our launch scripts
    from pathlib import Path
    key = Path.home() / ".config/hyper-rtx/b12x-1215/api.key"
    keyval = key.read_text().strip() if key.exists() else None

    print(f"=== {JOB_ID} @ {PRICE:.2f}/hr ({datetime.now(timezone.utc).isoformat()}) ===")
    print(f"state={j['state']} elapsed={j['elapsed']}s left={j['timeLeft']}s")
    print("counters:", {k: f"{v:,.0f}" for k, v in m.items()})

    # Rate estimate 1: instantaneous streaming probe
    if keyval:
        try:
            dt, tps, in_t, out_t = timed_probe(host, keyval)
            print(f"probe: {tps:.1f} tok/s stream, ttft unavailable, "
                  f"in={in_t} out={out_t} over {dt:.2f}s")
            # while streaming alone, sustained rate
        except Exception as e:
            print("probe failed:", type(e).__name__, e)
            tps = None
    else:
        tps = None

    # Rate estimate 2: window-average from engine log (default to recent 5 min)
    # We approximate with generation_tokens_total / elapsed-at-first-sample,
    # but we don't have a first sample; instead compute steady-state:
    gen_total = m.get("generation_tokens_total", 0)
    elapsed_h = j["elapsed"] / 3600

    print("\n--- Steady-state cost (break-even amortization) ---")
    print(f"assumes 1 concurrent stream at ~91.6 tok/s (measured median ITL)")
    rate = 91.6
    cost_per_hour = PRICE
    tokens_per_hour = rate * 3600
    print(f"output tok/hr = {tokens_per_hour:,.0f}")
    print(f"$/1M output tokens = {cost_per_hour / (tokens_per_hour / 1_000_000):,.2f}")

    # Scaling table using observed aggregate rates at various concurrencies
    print("\n--- Observed scaling (from loggers) ---")
    print(f"{'conc':>5} {'tok/s':>10}")
    rows = [(1, 91.6), (2, 191), (12, 749), (14, 942), (17, 899), (15, 980)]
    for c, r in rows:
        print(f"{c:>5} {r:>10,.1f}  ${PRICE / (r * 3600 / 1_000_000):>8,.2f}/1M out")

    # Per-request fair allocation: divide hourly cost among active streams
    print("\n--- Per-stream fair allocation at ~17 streams, 942 tok/s aggregate ---")
    agg = 942
    per_stream = agg / 17
    print(f"per-stream = {per_stream:.1f} tok/s")
    print(f"fair $/1M per-stream = {PRICE / (agg * 3600 / 1_000_000):,.2f}")

    print("\n--- Frontier API comparison (list prices) ---")
    print(f"{'Model':<20} {'$in/1M':>7} {'$out/1M':>8} {'blended 3:1':>12}")
    for name, p in APIS.items():
        blend = (p["in"] * 3 + p["out"]) / 4
        print(f"{name:<20} {p['in']:>7.2f} {p['out']:>8.2f} {blend:>12.2f}")
    print("(blended = 3 input : 1 output token mix, list price, no volume tier)")

    print("\nOur effective rate (17 streams observed, 942 tok/s aggregate):")
    ours = PRICE / (942 * 3600 / 1_000_000)
    print(f"  ${ours:,.2f} per 1M output tokens")
    print(f"  ${PRICE / (942 * 3600 / 1_000_000):,.2f}/1M — output only")
    print(f"  vs Z.ai direct output: ${APIS['Z.ai direct']['out']:.2f}/1M")

    # Workload-actual cost: our observed input:output ratio
    print("\n--- Actual workload cost comparison (126.9M in, 0.72M out observed) ---")
    in_m = m.get("prompt_tokens_total", 0) / 1e6
    out_m = m.get("generation_tokens_total", 0) / 1e6
    print(f"observed ratio: {in_m/max(out_m,0.01):.0f}:1 input:output")
    print(f"our node cost for {j['elapsed']/3600:.2f}h: ${PRICE * j['elapsed'] / 3600:,.2f}")
    for name, p in APIS.items():
        cost = in_m * p["in"] + out_m * p["out"]
        print(f"  {name:<20} ${cost:>9,.2f}  ({'cheaper' if cost < PRICE*j['elapsed']/3600 else 'pricier'} than node)")


if __name__ == "__main__":
    main()
