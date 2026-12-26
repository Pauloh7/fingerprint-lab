# How it works

[Back to the README](../README.md) · [Leia em português](how-it-works.pt-BR.md)

## What is recorded

| Layer | What is recorded |
|---|---|
| TLS | The raw ClientHello, read before the handshake, and its [JA3](https://github.com/salesforce/ja3) and [JA4](https://github.com/FoxIO-LLC/ja4) fingerprints |
| HTTP | HTTP/2 SETTINGS, WINDOW_UPDATE, PRIORITY and pseudo-header order ([Akamai format](https://www.blackhat.com/docs/eu-17/materials/eu-17-Shuster-Passive-Fingerprinting-Of-HTTP2-Clients-wp.pdf)), or the HTTP/1.1 header order |
| JavaScript | `navigator.webdriver`, User-Agent client hints, WebGL renderer, plugins, `window.chrome`, screen and window size, timezone, and whether the request headers agree with what JavaScript sees |

## The pieces

- `fplab/server.py`: a threaded TLS server. It peeks at the ClientHello with `MSG_PEEK`, so the bytes stay in the socket, parses it, completes a normal TLS handshake and serves HTTP/1.1 or HTTP/2 (via [h2](https://github.com/python-hyper/h2)) depending on ALPN.
- `fplab/tls.py`: ClientHello parser, JA3 and JA4. GREASE is removed, and a ClientHello split across records is supported.
- `fplab/http2.py`: reads the client's first frames and decodes the first header block with HPACK, for the Akamai fingerprint and the header order.
- `fplab/page.py`: the page the browsers load. Its script posts the JavaScript signals back.
- `clients/run_clients.py`: the 25 clients, including the two browsers opened by hand. `clients/puppeteer/run.ts` is the Puppeteer client, in TypeScript.
- `clients/fixes.py`: the launch flags and the User-Agent and Client Hints override used by the `*-fixed` clients.
- `scripts/report.py`: compares each client with the browser of its family, run by run, and writes [`results/RESULTS.md`](../results/RESULTS.md).
- `scripts/publish.py`: writes the public page, its data and the image of the README.

## The fixes

Each fix goes to the layer where the difference was:

| Layer | Difference | Fix |
|---|---|---|
| TLS | Puppeteer's own Chrome build | Launch the installed Chrome (`channel: "chrome"`) |
| JavaScript | `navigator.webdriver` true | `--disable-blink-features=AutomationControlled`, without `--enable-automation` |
| JavaScript | 800×600 screen, no taskbar | `--screen-info={0,0 1920x1080 workAreaBottom=40}` and a matching window; Playwright and Puppeteer stop emulating their viewport |
| HTTP and JavaScript | `HeadlessChrome` in the User-Agent | CDP `Network.setUserAgentOverride` with the User-Agent **and** the Client Hints the browser itself reports |

Reading the browser's own Client Hints needs a secure page: the starting `about:blank` of the automation tools had no `navigator.userAgentData`. The fixed clients read them on a second lab server, on another port, so the measured connection is a new one: no reused HTTP/2 connection and no TLS session resumption.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[clients,dev]"
python -m playwright install chromium firefox
python -m camoufox fetch
(cd clients/puppeteer && npm ci && npx puppeteer browsers install chrome)

pytest -q                                   # unit tests
python clients/run_clients.py --runs 3      # all clients, three times (or: --only requests chrome-real)
python scripts/report.py                    # writes results/RESULTS.md
python scripts/publish.py                   # writes docs/
python scripts/validate_peet.py             # optional: cross-check with tls.peet.ws
```

The browsers opened by hand are Google Chrome and Firefox at their default Windows install paths. On first use SeleniumBase downloads a chromedriver matching the installed Chrome into its own package folder.

Raw captures go to `results/raw/` and are not committed, because they contain the host's GPU, screen size, timezone and languages.

You can also run the server alone and open `https://localhost:8443/?client=my-browser` in any browser (accept the self-signed certificate):

```bash
python -m fplab.server
```
