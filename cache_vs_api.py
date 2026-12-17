#!/usr/bin/env python3
"""Cache-vs-API economics for a running Hyper job, using live vLLM counters.

Pulls cumulative token and prefix-cache counters from the engine, computes
what the same traffic would cost on per-token APIs as a function of THEIR
cache hit rate, and finds the break-even hit rate against the node.

Usage:
    python3 cache_vs_api.py <job-id> <price-per-hour> [api-in api-cached api-out]

Defaults price Z.ai direct: $1.40/M in, $0.26/M cached, $4.40/M out.
Node cost is always <price-per-hour> * elapsed.
"""
import json
import subprocess
import sys
import hypercli
import logging
from datetime import datetime, timezone

logging.disable(logging.CRITICAL)

JOB_ID = sys.argv[1]
PRICE = float(sys.argv[2])
API_IN, API_CACHED, API_OUT = (float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])) if len(sys.argv) > 5 else (1.40, 0.26, 4.40)

METRICS = "prompt_tokens_total generation_tokens_total prefix_cache_queries_total prefix_cache_hits_total"


def fetch():
    """One scrape of the engine counters + job metadata, on the host."""
    job = json.loads(subprocess.check_output(["hyper", "jobs", "get", JOB_ID, "--json"]))
    out = hypercli.HyperCLI().jobs.exec(
        JOB_ID,
        ["sh", "-c",
         f'curl -s --max-time 8 http://localhost:${{PORT:-8000}}/metrics | '
         f'grep -E "^vllm:({METRICS.replace(" ", "|")})\\{{" | sed -E "s/\\{{.*\\}}//"'],
    ).stdout
    m = {k.rsplit(" ", 1)[0].split(":")[1]: float(k.rsplit(" ", 1)[1]) for k in out.splitlines()}
    return job, m


def api_cost(queried, output, hit_rate, pin=API_IN, pc=API_CACHED, pout=API_OUT):
    """Cost of the same traffic on a per-token API at THEIR hit rate."""
    cached = queried * hit_rate
    fresh = queried - cached
    return fresh / 1e6 * pin + cached / 1e6 * pc + output / 1e6 * pout


def main():
    job, m = fetch()
    q, hits, out_tok = m["prefix_cache_queries_total"], m["prefix_cache_hits_total"], m["generation_tokens_total"]
    hours = job["elapsed"] / 3600
    node = PRICE * hours
    our_hr = hits / q

    print(f"=== {JOB_ID} @ ${PRICE:.2f}/hr | {datetime.now(timezone.utc).strftime('%H:%M:%S')} ===")
    print(f"uptime {hours:.2f}h | node cost ${node:,.2f}")
    print(f"\nengine counters (cumulative):")
    print(f"  cache queries:  {q:>14,.0f}")
    print(f"  cache hits:     {hits:>14,.0f}  ({our_hr * 100:.2f}% hit rate)")
    print(f"  fresh tokens:   {q - hits:>14,.0f}")
    print(f"  output tokens:  {out_tok:>14,.0f}")

    # break-even: hit rate where API cost = node cost
    # node = (q(1-h))pin + qh*pc + out*pout  =>  h = (q*pin + out*pout - node) / (q*(pin-pc))
    be = (q * API_IN + out_tok * API_OUT - node * 1e6) / (q * (API_IN - API_CACHED))

    print(f"\nAPI pricing: ${API_IN}/M in, ${API_CACHED}/M cached, ${API_OUT}/M out")
    print(f"break-even hit rate: {be * 100:.1f}%")
    print(f"\n{'their hit rate':>15} {'API cost':>10} {'vs node':>14}")
    for h in (1.0, our_hr, max(be, 0), 0.8, 0.5, 0.0):
        c = api_cost(q, out_tok, h)
        tag = "API cheaper" if c < node else "node cheaper"
        label = "100% (all cached)" if h == 1.0 else f"our rate ({our_hr*100:.1f}%)" if h == our_hr else f"break-even ({be*100:.1f}%)" if h == be else "cold cache" if h == 0 else f"{h*100:.0f}%"
        print(f"{label:>15} ${c:>9,.2f} {tag:>14} ({c/node:.2f}x)")

    print(f"\nverdict at OUR hit rate ({our_hr*100:.1f}%):")
    c = api_cost(q, out_tok, our_hr)
    print(f"  API: ${c:,.2f}  node: ${node:,.2f}  →  {'API' if c < node else 'node'} wins {max(c, node)/min(c, node):.2f}x")


if __name__ == "__main__":
    main()
