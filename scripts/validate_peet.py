"""Cross-check this lab's JA4 / HTTP2 fingerprints against tls.peet.ws.

The same client library hits both servers. JA4 sorts ciphers and extensions,
so it is stable even for clients that shuffle extension order (Chrome does).
JA3 is not compared for that reason.

Usage: python scripts/validate_peet.py
"""

from __future__ import annotations

import json
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402
import requests  # noqa: E402
from curl_cffi import requests as curl_requests  # noqa: E402

from fplab.server import start_in_thread  # noqa: E402

PEET = "https://tls.peet.ws/api/all"
PORT = 8445
OUT = Path(__file__).resolve().parent.parent / "results" / "validation"


def fetch(client: str, url: str) -> dict | None:
    if client == "requests":
        r = requests.get(url, verify=False, timeout=20)
    elif client == "httpx-h2":
        with httpx.Client(http2=True, verify=False, timeout=20) as c:
            r = c.get(url)
    elif client.startswith("curl_cffi-"):
        r = curl_requests.get(url, impersonate=client.split("-", 1)[1], verify=False, timeout=20)
    else:
        raise ValueError(client)
    return r.json() if "peet" in url else None


def main() -> int:
    server = start_in_thread(PORT, out_dir=OUT)
    time.sleep(0.3)
    rows = []
    for client in ["requests", "httpx-h2", "curl_cffi-chrome", "curl_cffi-firefox", "curl_cffi-safari"]:
        peet = fetch(client, PEET)
        fetch(client, f"https://localhost:{PORT}/?client={client}")
        time.sleep(0.2)
        mine = json.loads((OUT / f"{client}.json").read_text(encoding="utf-8"))["connection"]
        peet_h2 = (peet.get("http2") or {}).get("akamai_fingerprint")
        mine_h2 = (mine.get("http2") or {}).get("akamai_fingerprint")
        rows.append(
            {
                "client": client,
                "ja4_lab": mine["tls"]["ja4"],
                "ja4_peet": peet["tls"].get("ja4"),
                "ja4_match": mine["tls"]["ja4"] == peet["tls"].get("ja4"),
                "h2_lab": mine_h2,
                "h2_peet": peet_h2,
                "h2_match": mine_h2 == peet_h2,
            }
        )
    server.shutdown()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "peet_comparison.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for row in rows:
        print(json.dumps(row))
    return 0 if all(r["ja4_match"] and r["h2_match"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
