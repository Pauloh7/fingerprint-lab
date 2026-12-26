"""Build the public results: docs/results.json, the pages and the README image.

Usage: python scripts/publish.py

Reads results/raw/run-*/ through the same checks as scripts/report.py. Only the
differences and the fingerprints leave the raw captures: no GPU, screen size,
timezone or language of the host is published.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.report import BASELINES, FIXES, family, header, load_runs, merged_flags, product, versions  # noqa: E402

DOCS = ROOT / "docs"
TEMPLATE = Path(__file__).with_name("results.html")
LAYERS = ["tls", "http2", "headers", "user_agent", "javascript"]
HALF_FIX = "selenium-chrome-headless-ua-only"
CLIENT_HINTS = ("sec-ch-ua", "sec-ch-ua-mobile", "sec-ch-ua-platform")
# Groups of the page, in reading order. The image of the README has only the rows in IN_IMAGE.
GROUPS = {
    "libraries": ["requests", "httpx-http1", "httpx-http2", "curl_cffi-chrome", "curl_cffi-firefox"],
    "defaults": [
        "playwright-chromium-headless-shell", "playwright-chromium-new-headless", "playwright-chromium-headed",
        "playwright-chrome-headless", "playwright-firefox-headless", "puppeteer-headless",
        "selenium-chrome-headless", "selenium-chrome-headed",
    ],
    "stealth": [
        "camoufox-headless", "nodriver-headed", "nodriver-headless",
        "seleniumbase-uc-headed", "seleniumbase-cdp-headed", "seleniumbase-cdp-headless",
    ],
    "fixed": [HALF_FIX, "selenium-chrome-headless-fixed", "playwright-chrome-headless-fixed", "puppeteer-headless-fixed"],
}
IN_IMAGE = {
    "requests": "requests",
    "curl_cffi-chrome": "curl_cffi, as Chrome",
    "playwright-chromium-headless-shell": "Playwright, default",
    "puppeteer-headless": "Puppeteer, default",
    "selenium-chrome-headless": "Selenium, headless",
    HALF_FIX: "Selenium, only the User-Agent fixed",
    "selenium-chrome-headless-fixed": "Selenium, all the fixes",
    "camoufox-headless": "Camoufox",
    "nodriver-headless": "nodriver, headless",
}


def layer_of(flag: str) -> str:
    """The layer a difference reported by scripts/report.py belongs to."""
    if flag.startswith("JA4 "):
        return "tls"
    if flag.startswith("HTTP/2 "):
        return "http2"
    if flag.startswith("header list "):
        return "headers"
    if flag.startswith(("non-browser User-Agent", "`HeadlessChrome` in User-Agent", "User-Agent claims")):
        return "user_agent"
    return "javascript"


def compared(record: dict) -> tuple[str, str | None, list[str]]:
    """What a client that is no browser is compared by: JA4, HTTP/2 fingerprint and header order."""
    conn = record["connection"]
    names = [k.lower() for k, _ in record["request"]["headers"]]
    return conn["tls"]["ja4"], (conn.get("http2") or {}).get("akamai_fingerprint"), names


def describe(name: str, runs: list[dict]) -> dict:
    """One client: what differs in each layer, and in how many runs."""
    present = [r for r in runs if name in r]
    found: dict[str, list] = {layer: [] for layer in LAYERS}
    javascript = True
    for flag, times in merged_flags(name, runs).items():
        if flag == "no JavaScript executed":
            javascript = False
            continue
        found[layer_of(flag)].append({"text": flag, "runs": times})
    last = present[-1][name]
    if family(last) is None:
        # A library that does not claim to be a browser has no baseline of its own: compare it with both.
        for i, (layer, label) in enumerate((("tls", "JA4"), ("http2", "HTTP/2 fingerprint"), ("headers", "header list"))):
            # None: the client did not use HTTP/2, so there is nothing to compare
            times = sum(compared(r[name])[i] is not None and all(compared(r[name])[i] != compared(r[b])[i] for b in BASELINES.values())
                        for r in present)
            if times:
                found[layer].append({"text": f"{label} matches neither Chrome nor Firefox", "runs": times})
    return {
        "name": name,
        "claims": sorted({product(r[name]) for r in present}),
        "runs": len(present),
        "ja4": sorted({compared(r[name])[0] for r in present}),
        "http2": sorted({compared(r[name])[1] or "HTTP/1.1" for r in present}),
        "javascript": javascript,
        "layers": found,
    }


def state(client: dict, layer: str) -> str:
    """"differs" in every run, "sometimes", "same", or "none" when the client has nothing to compare there."""
    if layer == "javascript" and not client["javascript"]:
        return "none"
    if layer == "http2" and client["http2"] == ["HTTP/1.1"]:
        return "none"
    found = client["layers"][layer]
    if not found:
        return "same"
    return "differs" if any(f["runs"] == client["runs"] for f in found) else "sometimes"


def collect() -> dict:
    runs = load_runs()
    missing = [n for g in GROUPS.values() for n in [*g, *BASELINES.values()] if any(n not in r for r in runs)]
    if not runs or missing:
        raise SystemExit(f"not every client is in every run, nothing published: {sorted(set(missing))}")
    names = {n for g in GROUPS.values() for n in g} | set(BASELINES.values())
    if extra := sorted({n for r in runs for n in r} - names):
        raise SystemExit(f"clients with no group: {extra}")
    clients = {n: describe(n, runs) for g in GROUPS.values() for n in g}
    for c in clients.values():
        c["states"] = {layer: state(c, layer) for layer in LAYERS}
    lost = [h for h in CLIENT_HINTS if all(
        header(r[FIXES[HALF_FIX]], h) and header(r["chrome-real"], h) and not header(r[HALF_FIX], h) for r in runs)]
    return {
        "measured_on": max(r["chrome-real"]["captured_at"] for r in runs)[:10],
        "runs": len(runs),
        "browsers": {b: product(runs[-1][n]) for b, n in BASELINES.items()},
        "versions": versions(),
        "headers_lost_by_half_fix": lost,
        "groups": GROUPS,
        "clients": clients,
    }


THEMES = {
    "light": {"bg": "#ffffff", "ink": "#191919", "soft": "#666666", "line": "#e3e3e3", "differs": "#f47230", "same": "#257de0"},
    "dark": {"bg": "#191919", "ink": "#efefef", "soft": "#9c9c9c", "line": "#383838", "differs": "#e76624", "same": "#338ced"},
}
COLUMNS = ["TLS", "HTTP/2", "Headers", "User-Agent", "JavaScript"]


def mark(kind: str, x: float, y: float, t: dict) -> str:
    """A state as a shape, so that it does not depend on the color."""
    if kind == "same":
        return f'<circle cx="{x}" cy="{y}" r="4" fill="{t["same"]}"/>'
    if kind == "none":
        return f'<line x1="{x - 6}" x2="{x + 6}" y1="{y}" y2="{y}" stroke="{t["soft"]}" stroke-width="2"/>'
    fill = t["differs"] if kind == "differs" else "none"
    return f'<rect x="{x - 9}" y="{y - 9}" width="18" height="18" rx="4" fill="{fill}" stroke="{t["differs"]}" stroke-width="2"/>'


def layers_svg(data: dict, theme: str) -> str:
    t = THEMES[theme]
    row, top, left, step = 36, 84, 372, 112
    height = top + row * len(IN_IMAGE) + 52
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {height}" width="900" height="{height}" role="img" '
        'aria-label="In which layer each tool differs from a browser opened by hand" '
        'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">',
        f'<rect width="900" height="{height}" rx="8" fill="{t["bg"]}"/>',
    ]
    for i, title in enumerate(COLUMNS):
        out.append(f'<text x="{left + i * step}" y="44" text-anchor="middle" font-size="15" font-weight="600" fill="{t["ink"]}">{title}</text>')
    for i, (name, label) in enumerate(IN_IMAGE.items()):
        y = top + i * row
        out.append(f'<line x1="28" x2="872" y1="{y - row / 2}" y2="{y - row / 2}" stroke="{t["line"]}"/>')
        out.append(f'<text x="28" y="{y + 5}" font-size="15" fill="{t["ink"]}">{escape(label)}</text>')
        for j, layer in enumerate(LAYERS):
            out.append(mark(data["clients"][name]["states"][layer], left + j * step, y, t))
    y, x = height - 26, 38
    shown = {data["clients"][n]["states"][layer] for n in IN_IMAGE for layer in LAYERS}
    for kind, label, width in (("differs", "differs from the real browser", 236), ("sometimes", "in some of the runs", 170),
                               ("same", "no difference found", 170), ("none", "nothing to compare", 0)):
        if kind in shown:
            out.append(mark(kind, x, y, t))
            out.append(f'<text x="{x + 18}" y="{y + 5}" font-size="13" fill="{t["soft"]}">{label}</text>')
            x += width
    out.append("</svg>")
    return "\n".join(out) + "\n"


def render(data: dict, lang: str) -> str:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")  # "</" would close the script element
    return TEMPLATE.read_text(encoding="utf-8").replace("__LANG__", lang).replace("__DATA__", payload)


def main() -> None:
    data = collect()
    DOCS.mkdir(exist_ok=True)
    files = {
        "results.json": json.dumps(data, ensure_ascii=False, indent=1) + "\n",
        "index.html": render(data, "en"),
        "pt.html": render(data, "pt-BR"),
        "layers-light.svg": layers_svg(data, "light"),
        "layers-dark.svg": layers_svg(data, "dark"),
        ".nojekyll": "",
    }
    for name, text in files.items():
        (DOCS / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(files)} files to docs, measured on {data['measured_on']} ({dt.date.today()} today)")


if __name__ == "__main__":
    main()
