#!/usr/bin/env python3
"""Fetch live provider pricing from the OpenRouter endpoint registry.

Writes openrouter_rates.csv (one row per provider endpoint) and prints a
summary. Only >=1M-context endpoints are kept, because the workloads here
need full 1M windows; smaller-context listings are reported as dropped.

Models fetched:
    z-ai/glm-5.3-flash   (HyperCLI Free/Solo/Team plans)
    z-ai/glm-5.3         (full GLM-5.3, our B200 lane)
    moonshotai/kimi-k3.1-pro

Usage: python3 fetch_rates.py
"""
import csv
import json
from pathlib import Path
from datetime import datetime, timezone

import requests

HERE = Path(__file__).parent
MODELS = ["z-ai/glm-5.3-flash", "z-ai/glm-5.3", "moonshotai/kimi-k3.1-pro"]

def main():
    rows, dropped = [], []
    for mid in MODELS:
        r = requests.get(f"https://openrouter.ai/api/v1/models/{mid}/endpoints", timeout=20)
        r.raise_for_status()
        eps = r.json()["data"]["endpoints"]
        for e in eps:
            p = e["pricing"]
            try:
                rec = dict(
                    model=mid,
                    provider=e["provider_name"],
                    tag=e.get("tag", ""),
                    context=e.get("context_length") or 0,
                    in_per_m=float(p["prompt"]) * 1e6,
                    cache_per_m=float(p.get("input_cache_read") or p["prompt"]) * 1e6,
                    out_per_m=float(p["completion"]) * 1e6,
                )
            except (KeyError, ValueError, TypeError):
                continue
            (rows if rec["context"] >= 1_000_000 else dropped).append(rec)

    out = HERE / "openrouter_rates.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    meta = HERE / "openrouter_rates.meta.json"
    meta.write_text(json.dumps(dict(
        fetched=datetime.now(timezone.utc).isoformat(),
        source="openrouter.ai/api/v1/models/<model>/endpoints",
        kept=len(rows), dropped=len(dropped),
        dropped_detail=sorted({f"{d['provider']} {d['model']} ctx={d['context']}" for d in dropped}),
    ), indent=2) + "\n")

    for mid in MODELS:
        rs = [r for r in rows if r["model"] == mid]
        rs.sort(key=lambda r: r["in_per_m"])
        print(f"\n{mid}: {len(rs)} endpoints >=1M context")
        for r in rs[:5]:
            print(f"  {r['provider']:<20} in=${r['in_per_m']:.4f} cache=${r['cache_per_m']:.4f} out=${r['out_per_m']:.3f}")
        print(f"  ... {len(rs)-5} more" if len(rs) > 5 else "")
    print(f"\nwrote {out.name} ({len(rows)} rows) and {meta.name}")
    for d in sorted({f"{x['provider']} ({x['model']}, ctx {x['context']:,})" for x in dropped}):
        print(f"dropped: {d}")

if __name__ == "__main__":
    main()
