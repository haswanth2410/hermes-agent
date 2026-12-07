"""Free crypto data brief: Hyperliquid perps, DefiLlama and four news RSS feeds.

No API keys. Prints a plain-text brief to feed into the X skills.

    python3 .claude/scripts/crypto_brief.py [--coins BTC,ETH,SOL,HYPE] [--news 5]
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HL = "https://api.hyperliquid.xyz/info"
FEEDS = {
    "The Block": "https://www.theblock.co/rss.xml",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "Decrypt": "https://decrypt.co/feed",
    "DL News": "https://www.dlnews.com/arc/outboundfeeds/rss/",
}
UA = {"User-Agent": "crypto-brief/1.0"}


def get(url: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(UA, **({"Content-Type": "application/json"} if body is not None else {}))
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as r:
        return r.read()


def hyperliquid(coins: list[str]) -> list[str]:
    meta, ctxs = json.loads(get(HL, {"type": "metaAndAssetCtxs"}))
    rows = {u["name"]: c for u, c in zip(meta["universe"], ctxs)}
    top_oi = sorted(rows.items(), key=lambda kv: -float(kv[1]["openInterest"]) * float(kv[1]["markPx"]))[:5]
    out = []
    for name in coins:
        c = rows.get(name)
        if not c:
            continue
        mark, prev = float(c["markPx"]), float(c["prevDayPx"])
        oi_usd = float(c["openInterest"]) * mark
        out.append(f"{name}: ${mark:,.2f} ({(mark / prev - 1) * 100:+.1f}% 24h) | funding "
                   f"{float(c['funding']) * 100:+.4f}%/h | OI ${oi_usd / 1e6:,.0f}M | 24h vol "
                   f"${float(c['dayNtlVlm']) / 1e6:,.0f}M")
    out.append("Top OI: " + ", ".join(
        f"{n} ${float(c['openInterest']) * float(c['markPx']) / 1e9:,.2f}B" for n, c in top_oi))
    return out


def defillama() -> list[str]:
    stables = json.loads(get("https://stablecoins.llama.fi/stablecoins"))["peggedAssets"]
    total = sum((a.get("circulating") or {}).get("peggedUSD", 0) for a in stables)
    top = ", ".join(f"{a['symbol']} ${a['circulating']['peggedUSD'] / 1e9:,.1f}B" for a in stables[:3])
    chains = sorted(json.loads(get("https://api.llama.fi/v2/chains")), key=lambda c: -(c.get("tvl") or 0))[:5]
    # Perp DEX volumes (/overview/derivatives) are paid on DefiLlama; spot DEX volumes are free.
    spot = json.loads(get("https://api.llama.fi/overview/dexs?excludeTotalDataChart=true"
                          "&excludeTotalDataChartBreakdown=true"))
    dex = sorted(spot.get("protocols", []), key=lambda p: -(p.get("total24h") or 0))[:5]
    return [
        f"Stablecoins: ${total / 1e9:,.1f}B total ({top})",
        "Top chains by TVL: " + ", ".join(f"{c['name']} ${c['tvl'] / 1e9:,.1f}B" for c in chains),
        f"Spot DEX volume 24h: ${(spot.get('total24h') or 0) / 1e9:,.2f}B | top: " + ", ".join(
            f"{p['name']} ${(p.get('total24h') or 0) / 1e9:,.2f}B" for p in dex),
    ]


def headlines(n: int) -> list[str]:
    def one(item):
        name, url = item
        xml = get(url).decode("utf-8", "replace")
        titles = re.findall(r"<item>.*?<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", xml, re.S)
        return [f"[{name}] {t.strip()}" for t in titles[:n]]

    with ThreadPoolExecutor(4) as ex:
        return [line for lines in ex.map(one, FEEDS.items()) for line in lines]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coins", default="BTC,ETH,SOL,HYPE")
    ap.add_argument("--news", type=int, default=5)
    a = ap.parse_args()
    for title, fn in (("HYPERLIQUID", lambda: hyperliquid(a.coins.split(","))),
                      ("DEFILLAMA", defillama), ("NEWS", lambda: headlines(a.news))):
        print(f"== {title}")
        try:
            print("\n".join(fn()))
        except Exception as e:  # one dead source must not hide the others
            print(f"(unavailable: {e})")
        print()


if __name__ == "__main__":
    main()
