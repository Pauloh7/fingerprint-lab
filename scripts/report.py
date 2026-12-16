"""Build results/RESULTS.md from results/raw/*.json.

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
PACKAGES = ["requests", "httpx", "curl_cffi", "playwright", "camoufox", "selenium", "nodriver"]


def is_grease_hex(value: str) -> bool:
    v = int(value, 16)
    return (v & 0x0F0F) == 0x0A0A and (v >> 8) == (v & 0xFF)


def load_all() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(RAW.glob("*.json"))}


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
    uad = js.get("user_agent_data")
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
    records = load_all()
    host_platform = (records.get("chrome-real", {}).get("browser") or {}).get("platform", "")
    order = ["chrome-real", "firefox-real"] + [n for n in records if n not in BASELINES.values()]
    lines = [
        "# Results",
        "",
        f"Generated {dt.date.today().isoformat()} on {platform.system()} {platform.release()} "
        f"({platform.version()}), Python {platform.python_version()}.",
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
    for name in order:
        rec = records.get(name)
        if rec is None:
            continue
        fam = family(rec)
        base = records.get(BASELINES[fam]) if fam else None
        conn = rec["connection"]
        # The Akamai format uses "|", which would split a Markdown table cell.
        h2 = (conn.get("http2") or {}).get("akamai_fingerprint", "-").replace("|", "\\|")
        found = flags(name, rec, base, host_platform)
        if name in BASELINES.values():
            found = ["baseline"] + found
        lines.append(
            f"| `{name}` | {product(rec)} | {conn['alpn_negotiated'] or '-'} | `{conn['tls']['ja4']}` "
            f"| `{h2}` | {'; '.join(found) or 'none'} |"
        )
    lines += [
        "",
        "Raw data for each client (full ClientHello, HTTP/2 frames, headers and JavaScript "
        "signals) is in `results/raw/<client>.json`.",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
