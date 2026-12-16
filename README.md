# fingerprint-lab

A small HTTPS server that records what a scraping client reveals about itself, and a
runner that points 18 clients at it: plain HTTP libraries, TLS-impersonation
libraries, and automated browsers. Each one is compared with the same browser
launched by hand, with no automation.

The server looks at three layers:

| Layer | What is recorded |
|---|---|
| TLS | The raw ClientHello, read before the handshake, and its [JA3](https://github.com/salesforce/ja3) and [JA4](https://github.com/FoxIO-LLC/ja4) fingerprints |
| HTTP | HTTP/2 SETTINGS, WINDOW_UPDATE, PRIORITY and pseudo-header order ([Akamai format](https://www.blackhat.com/docs/eu-17/materials/eu-17-Shuster-Passive-Fingerprinting-Of-HTTP2-Clients-wp.pdf)), or the HTTP/1.1 header order |
| JavaScript | `navigator.webdriver`, User-Agent client hints, WebGL renderer, plugins, `window.chrome`, screen, timezone, permissions consistency |

All measurements run against `localhost`. Nothing here targets or bypasses a
third-party website.

## Findings

Run on 2026-12-16, Windows 11, Google Chrome 159 and Firefox 162 as baselines.
Full table: [`results/RESULTS.md`](results/RESULTS.md).

1. **Driving the installed Chrome keeps its network fingerprint.** nodriver, Selenium
   and Playwright with `channel="chrome"` produced the same JA4, HTTP/2 fingerprint and
   header order as Chrome opened by hand.
2. **Bundled browsers differ at the TLS layer.** Playwright's Chromium 151 lacked
   extension `0xca34`, Puppeteer's Chrome for Testing 160 sent an extra extension
   `0x12e0`, and Playwright's Firefox 153 offered an extra cipher (`0xc00a`). These
   builds are also different versions from the baselines; I did not test whether the
   difference comes from the version or from the build.
3. **curl_cffi matches at the TLS and HTTP/2 level.** Its `chrome` and `firefox`
   targets produced the baselines' exact JA4 and Akamai fingerprints. The `chrome`
   target differed only in headers: an extra `cache-control`, and a User-Agent
   claiming Chrome 154 on macOS on a Windows host.
4. **Plain `requests` and `httpx` are a different TLS stack.** Both have JA4
   `t13d1812h1_…` (Python's OpenSSL, `http/1.1` as the first ALPN). `httpx` over
   HTTP/2 sends SETTINGS that match neither browser.
5. **The JavaScript layer gives most automation away.** `navigator.webdriver` was
   `true` for Playwright, Selenium (headed too) and Puppeteer, and `false` for
   nodriver and Camoufox. Every headless Chrome mode put `HeadlessChrome` in the
   User-Agent, nodriver's included.
6. **Playwright's default headless mode (headless shell) showed the most
   differences:** `HeadlessChrome` in the client-hint brands, SwiftShader (software)
   WebGL, 0 plugins, no `window.chrome`, `Notification.permission` "denied" while the
   Permissions API said "prompt", and no `accept-language` header.
7. **Camoufox randomizes its identity per launch.** The three launches I recorded
   reported Linux at 1920×1080, Windows at 2560×1600, and Windows at 1536×864 with
   1.25 scaling, all on the same Windows machine. Its JA4 and HTTP/2 fingerprint matched real Firefox 162.
8. Only `nodriver-headed` and `camoufox-headless` showed no difference in these checks.
   That is a statement about these checks, not a claim that they are undetectable.

## Validation

`scripts/validate_peet.py` sends the same five library clients to this server and to
[tls.peet.ws](https://tls.peet.ws), an independent fingerprinting service. On
2026-12-16 all five matched on JA4 and on the HTTP/2 fingerprint
([`results/validation/peet_comparison.json`](results/validation/peet_comparison.json)).
The unit tests parse ClientHellos this lab captured from three of those clients and
check them against the JA4 that tls.peet.ws reported.

## How it works

- `fplab/server.py`: a threaded TLS server. It peeks at the ClientHello with
  `MSG_PEEK` (so the bytes stay in the socket), parses it, then completes a normal TLS
  handshake and serves HTTP/1.1 or HTTP/2 (via [h2](https://github.com/python-hyper/h2))
  depending on ALPN.
- `fplab/tls.py`: ClientHello parser, JA3 and JA4 (GREASE removed, ClientHello split
  across records supported).
- `fplab/http2.py`: reads the client's first frames and decodes the first header
  block with HPACK to get the Akamai fingerprint and header order.
- `fplab/page.py`: the page browsers load; its script posts JavaScript signals back.
- `clients/run_clients.py`: the 18 clients, including the two hand-launched
  baselines. `clients/puppeteer/run.ts` is the Puppeteer client in TypeScript.
- `scripts/report.py`: compares each client with its baseline and writes
  `results/RESULTS.md`.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[clients,dev]"
python -m playwright install chromium firefox
python -m camoufox fetch
(cd clients/puppeteer && npm ci && npx puppeteer browsers install chrome)

pytest -q                          # unit tests
python clients/run_clients.py      # all clients (or: --only requests chrome-real)
python scripts/report.py           # writes results/RESULTS.md
python scripts/validate_peet.py    # optional: cross-check with tls.peet.ws
```

The baselines expect Google Chrome and Firefox at their default Windows install
paths. Raw captures go to `results/raw/` and are not committed, because they contain
the host's GPU, screen size, timezone and languages.

You can also run the server alone and open `https://localhost:8443/?client=my-browser`
in any browser (accept the self-signed certificate):

```bash
python -m fplab.server
```

## Limitations

- One machine, one day. Versions change these results; rerun before relying on them.
- Browser baselines use a fresh profile. Chrome needs `--ignore-certificate-errors`
  for the self-signed certificate; this does not change the ClientHello.
- Opening the installed Firefox can trigger Firefox's own updater. During this run it
  updated Firefox from 158 to 162; JA4 and the HTTP/2 fingerprint were the same on both.
- No QUIC/HTTP/3, no TCP/IP-level fingerprint, no behavioural signals (mouse,
  timing), no canvas or audio hashing.
- The JA4 ALPN rule for non-alphanumeric values follows my reading of the spec and is
  not covered by the external validation.
