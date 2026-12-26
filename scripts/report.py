"""Build results/RESULTS.md from results/raw/run-*/*.json.

Every client is compared with the real browser of its family (Chrome or
Firefox, launched without any automation). The report lists only measured
differences; it does not say which websites would block which client.

Usage: python scripts/report.py
"""

from __future__ import annotations

import datetime as dt
import json
import platform
import re
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
OUT = ROOT / "results" / "RESULTS.md"
BASELINES = {"chrome": "chrome-real", "firefox": "firefox-real"}
PACKAGES = ["requests", "httpx", "curl_cffi", "playwright", "camoufox", "selenium", "seleniumbase", "nodriver"]
# Client with fixes applied -> the same client without them (see clients/fixes.py).
FIXES = {
    "selenium-chrome-headless-ua-only": "selenium-chrome-headless",
    "selenium-chrome-headless-fixed": "selenium-chrome-headless",
    "playwright-chrome-headless-fixed": "playwright-chrome-headless",
    "puppeteer-headless-fixed": "puppeteer-headless",
}
FIX_NOTES = {
    "selenium-chrome-headless-ua-only": "webdriver flag off; User-Agent string overridden over CDP, no Client Hints",
    "selenium-chrome-headless-fixed": "webdriver flag off; 1920x1080 screen with taskbar; "
    "User-Agent and Client Hints overridden over CDP",
    "playwright-chrome-headless-fixed": "webdriver flag off; 1920x1080 screen with taskbar, no viewport "
    "emulation; User-Agent and Client Hints overridden over CDP",
    "puppeteer-headless-fixed": "installed Chrome (`channel: \"chrome\"`); webdriver flag off; 1920x1080 "
    "screen with taskbar, no viewport emulation; User-Agent and Client Hints overridden",
}


def sec_ch_ua(brands: list[dict]) -> str:
    """The sec-ch-ua header value Chrome builds from userAgentData brands."""
    return ", ".join(f'"{b["brand"]}";v="{b["version"]}"' for b in brands)


def is_grease_hex(value: str) -> bool:
    v = int(value, 16)
    return (v & 0x0F0F) == 0x0A0A and (v >> 8) == (v & 0xFF)


def load_runs() -> list[dict[str, dict]]:
    """One dictionary (client -> capture) for each run of clients/run_clients.py."""
    folders = sorted(RAW.glob("run-*"), key=lambda p: int(p.name.split("-")[1]))
    return [{p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(f.glob("*.json"))} for f in folders]


def header(record: dict, name: str) -> str:
    return next((v for k, v in record["request"]["headers"] if k.lower() == name), "")


def family(record: dict) -> str | None:
    ua = header(record, "user-agent")
    if "Firefox/" in ua:
        return "firefox"
    if "Chrome/" in ua:
        return "chrome"
    return None


def product(record: dict) -> str:
    ua = header(record, "user-agent")
    m = re.search(r"(HeadlessChrome|Chrome|Firefox)/([\d.]+)", ua)
    if m:
        return f"{m.group(1)} {m.group(2).split('.')[0]}"
    return ua.split(" ")[0] or "-"


def tls_sets(record: dict) -> tuple[set[str], set[str]]:
    _, ciphers, exts, _ = record["connection"]["tls"]["ja4_r"].split("_", 3)
    return set(ciphers.split(",")) - {""}, set(exts.split(",")) - {""}


def tls_diff(record: dict, base: dict) -> str:
    c1, e1 = tls_sets(record)
    c0, e0 = tls_sets(base)
    parts = []
    for label, extra, missing in (("cipher", c1 - c0, c0 - c1), ("ext", e1 - e0, e0 - e1)):
        parts += [f"+{label} 0x{x}" for x in sorted(extra) if not is_grease_hex(x)]
        parts += [f"-{label} 0x{x}" for x in sorted(missing) if not is_grease_hex(x)]
    return ", ".join(parts)


def flags(name: str, record: dict, base: dict | None, host_platform: str) -> list[str]:
    out: list[str] = []
    conn = record["connection"]
    fam = family(record)
    ua = header(record, "user-agent")
    if base is not None and name != BASELINES.get(fam or ""):
        if conn["tls"]["ja4"] != base["connection"]["tls"]["ja4"]:
            out.append(f"JA4 differs from real {fam} ({tls_diff(record, base)})")
        h2 = (conn.get("http2") or {}).get("akamai_fingerprint")
        h2_base = (base["connection"].get("http2") or {}).get("akamai_fingerprint")
        if h2 != h2_base:
            out.append("HTTP/2 fingerprint differs from real " + fam)
        order = [k.lower() for k, _ in record["request"]["headers"]]
        order_base = [k.lower() for k, _ in base["request"]["headers"]]
        if order != order_base:
            extra = [k for k in order if k not in order_base]
            missing = [k for k in order_base if k not in order]
            detail = ", ".join([f"+{k}" for k in extra] + [f"-{k}" for k in missing]) or "same names, other order"
            out.append(f"header list differs ({detail})")
    if fam is None:
        out.append(f"non-browser User-Agent `{ua.split(' ')[0]}`")
    if "HeadlessChrome" in ua:
        out.append("`HeadlessChrome` in User-Agent")
    if host_platform == "Win32" and ("Macintosh" in ua or "Linux" in ua):
        os_name = "macOS" if "Macintosh" in ua else "Linux"
        out.append(f"User-Agent claims {os_name}; host is Windows")

    js = record.get("browser")
    if js is None:
        out.append("no JavaScript executed")
        return out
    if js.get("webdriver") is True:
        out.append("`navigator.webdriver` is true")
    # Consistency between what the request headers say and what JavaScript sees.
    if js.get("user_agent") and js["user_agent"] != ua:
        out.append("`navigator.userAgent` differs from the User-Agent header")
    uad = js.get("user_agent_data")
    base_js = (base or {}).get("browser") or {}
    if fam == "chrome" and isinstance(base_js.get("user_agent_data"), dict):
        if not isinstance(uad, dict):
            out.append("`navigator.userAgentData` missing")
        elif not uad.get("brands"):
            out.append("`navigator.userAgentData.brands` empty")
    # Screen and window: checks that do not depend on this host's monitor.
    screen = js.get("screen") if isinstance(js.get("screen"), dict) else {}
    window = js.get("window") if isinstance(js.get("window"), dict) else {}
    if (screen.get("width"), screen.get("height")) == (800, 600):
        out.append("screen 800x600 (headless default)")
    if screen and screen.get("avail_width") == screen.get("width") and screen.get(
        "avail_height"
    ) == screen.get("height"):
        out.append("screen has no taskbar area (available size = full size)")
    inner, outer = window.get("inner"), window.get("outer")
    if outer == [0, 0]:
        out.append("window outer size 0x0 when the page script ran")
    elif inner and outer and (inner[0] > outer[0] or inner[1] > outer[1]):
        out.append("window inner size larger than outer size")
    ch_header = header(record, "sec-ch-ua")
    if isinstance(uad, dict) and ch_header and ch_header != sec_ch_ua(uad.get("brands", [])):
        out.append("`sec-ch-ua` header differs from userAgentData brands")
    if isinstance(uad, dict) and any("Headless" in b.get("brand", "") for b in uad.get("brands", [])):
        out.append("`HeadlessChrome` in userAgentData brands")
    gl = js.get("webgl") if isinstance(js.get("webgl"), dict) else {}
    renderer = f"{gl.get('unmasked_renderer') or ''} {gl.get('renderer') or ''}"
    if re.search(r"SwiftShader|llvmpipe", renderer, re.I):
        out.append("software WebGL (SwiftShader)")
    if fam == "chrome":
        if js.get("plugins") == 0:
            out.append("0 plugins")
        if js.get("window_chrome") == "undefined":
            out.append("`window.chrome` missing")
    perm = js.get("permissions")
    if isinstance(perm, dict) and perm.get("notification_permission") == "denied" and perm.get(
        "permissions_api"
    ) == "prompt":
        out.append("Notification.permission `denied` but Permissions API `prompt`")
    return out


def merged_flags(name: str, runs: list[dict[str, dict]]) -> dict[str, int]:
    """Every difference of a client and the number of runs that had it. Each run is compared with its own baseline."""
    counts: dict[str, int] = {}
    for records in runs:
        if name not in records:
            continue
        rec, fam = records[name], family(records[name])
        host = (records.get("chrome-real", {}).get("browser") or {}).get("platform", "")
        for flag in flags(name, rec, records.get(BASELINES[fam]) if fam else None, host):
            counts[flag] = counts.get(flag, 0) + 1
    return counts


def versions() -> list[str]:
    rows = []
    for pkg in PACKAGES:
        try:
            rows.append(f"{pkg} {metadata.version(pkg)}")
        except metadata.PackageNotFoundError:
            pass
    pkg_json = ROOT / "clients" / "puppeteer" / "node_modules" / "puppeteer" / "package.json"
    if pkg_json.exists():
        rows.append("puppeteer " + json.loads(pkg_json.read_text(encoding="utf-8"))["version"])
    return rows


def main() -> None:
    runs = load_runs()
    if not runs:
        raise SystemExit("no captures in results/raw/run-*: run clients/run_clients.py first")
    records = {name: rec for run in runs for name, rec in run.items()}  # network columns: the last run
    order = ["chrome-real", "firefox-real"] + [n for n in records if n not in BASELINES.values()]
    lines = [
        "# Results",
        "",
        f"Generated {dt.date.today().isoformat()} on {platform.system()} {platform.release()} "
        f"({platform.version()}), Python {platform.python_version()}. Runs: {len(runs)}. A difference that was not "
        "in every run says in how many it was.",
        "",
        "Baselines: `chrome-real` and `firefox-real` are the installed Google Chrome and Firefox, "
        "launched with a fresh profile and no automation. Every other client is compared with the "
        "baseline of its family. Differences are what this server measured; they are not claims "
        "about what any particular anti-bot product checks.",
        "",
        "Library versions: " + ", ".join(versions()) + ".",
        "",
        "| Client | Claims to be | ALPN | JA4 | HTTP/2 (Akamai) | Differences found |",
        "|---|---|---|---|---|---|",
    ]
    def found_for(name: str) -> list[str]:
        total = sum(name in run for run in runs)
        return [f if n == total else f"{f} ({n} of {total} runs)" for f, n in merged_flags(name, runs).items()]

    for name in order:
        rec = records.get(name)
        if rec is None:
            continue
        conn = rec["connection"]
        # The Akamai format uses "|", which would split a Markdown table cell.
        h2 = (conn.get("http2") or {}).get("akamai_fingerprint", "-").replace("|", "\\|")
        found = found_for(name)
        if name in BASELINES.values():
            found = ["baseline"] + found
        lines.append(
            f"| `{name}` | {product(rec)} | {conn['alpn_negotiated'] or '-'} | `{conn['tls']['ja4']}` "
            f"| `{h2}` | {'; '.join(found) or 'none'} |"
        )
    pairs = [(fixed, before) for fixed, before in FIXES.items() if fixed in records and before in records]
    if pairs:
        lines += [
            "",
            "## Before and after the fixes",
            "",
            "Each fixed client is the client above with the changes in `clients/fixes.py` "
            "(and `clients/puppeteer/run.ts`). Both columns come from the same run.",
            "",
            "| Fixed client | What changed | Differences before | Differences after |",
            "|---|---|---|---|",
        ]
        for fixed, before in pairs:
            lines.append(
                f"| `{fixed}` | {FIX_NOTES[fixed]} | {'; '.join(found_for(before)) or 'none'} "
                f"| {'; '.join(found_for(fixed)) or 'none'} |"
            )
    lines += [
        "",
        "Raw data for each client (full ClientHello, HTTP/2 frames, headers and JavaScript "
        "signals) is in `results/raw/run-<n>/<client>.json`.",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
