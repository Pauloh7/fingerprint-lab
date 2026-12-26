# Results

Generated 2026-12-26 on Windows 11 (10.0.26300), Python 3.12.10. Runs: 3. A difference that was not in every run says in how many it was.

Baselines: `chrome-real` and `firefox-real` are the installed Google Chrome and Firefox, launched with a fresh profile and no automation. Every other client is compared with the baseline of its family. Differences are what this server measured; they are not claims about what any particular anti-bot product checks.

Library versions: requests 2.34.2, httpx 0.29.0, curl_cffi 0.17.1, playwright 1.62.0, camoufox 0.5.11, selenium 4.55.0, seleniumbase 4.60.5, nodriver 0.50.99, puppeteer 26.2.0.

| Client | Claims to be | ALPN | JA4 | HTTP/2 (Akamai) | Differences found |
|---|---|---|---|---|---|
| `chrome-real` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | baseline |
| `firefox-real` | Firefox 162 | h2 | `t13d1517h2_8daaf6152771_3cbfd9057e0d` | `1:65536;2:0;4:131072;5:16384\|12517377\|0\|m,p,a,s` | baseline |
| `camoufox-headless` | Firefox 159 | h2 | `t13d1517h2_8daaf6152771_3cbfd9057e0d` | `1:65536;2:0;4:131072;5:16384\|12517377\|0\|m,p,a,s` | User-Agent claims macOS; host is Windows (2 of 3 runs) |
| `curl_cffi-chrome` | Chrome 154 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | header list differs (+cache-control); User-Agent claims macOS; host is Windows; no JavaScript executed |
| `curl_cffi-firefox` | Firefox 160 | h2 | `t13d1517h2_8daaf6152771_3cbfd9057e0d` | `1:65536;2:0;4:131072;5:16384\|12517377\|0\|m,p,a,s` | no JavaScript executed |
| `httpx-http1` | python-httpx/0.29.0 | http/1.1 | `t13d1812h1_85036bcba153_d41ae481755e` | `-` | non-browser User-Agent `python-httpx/0.29.0`; no JavaScript executed |
| `httpx-http2` | python-httpx/0.29.0 | h2 | `t13d1812h1_85036bcba153_d41ae481755e` | `1:4096;2:0;4:65535;5:16384;3:100;6:65536\|16777216\|0\|m,a,s,p` | non-browser User-Agent `python-httpx/0.29.0`; no JavaScript executed |
| `nodriver-headed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran |
| `nodriver-headless` | HeadlessChrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | `HeadlessChrome` in User-Agent; screen 800x600 (headless default); screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran |
| `playwright-chrome-headless-fixed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran |
| `playwright-chrome-headless` | HeadlessChrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran |
| `playwright-chromium-headed` | Chrome 151 | h2 | `t13d1516h2_8daaf6152771_806a8c22fdea` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | JA4 differs from real chrome (-ext 0xca34); `navigator.webdriver` is true; screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran |
| `playwright-chromium-headless-shell` | HeadlessChrome 151 | h2 | `t13d1516h2_8daaf6152771_806a8c22fdea` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | JA4 differs from real chrome (-ext 0xca34); header list differs (-accept-language); `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen has no taskbar area (available size = full size); `HeadlessChrome` in userAgentData brands; software WebGL (SwiftShader); 0 plugins; `window.chrome` missing; Notification.permission `denied` but Permissions API `prompt` |
| `playwright-chromium-new-headless` | HeadlessChrome 151 | h2 | `t13d1516h2_8daaf6152771_806a8c22fdea` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | JA4 differs from real chrome (-ext 0xca34); `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran |
| `playwright-firefox-headless` | Firefox 153 | h2 | `t13d1617h2_86a278354501_3cbfd9057e0d` | `1:65536;2:0;4:131072;5:16384\|12517377\|0\|m,p,a,s` | JA4 differs from real firefox (+cipher 0xc00a); `navigator.webdriver` is true |
| `puppeteer-headless-fixed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran (1 of 3 runs) |
| `puppeteer-headless` | HeadlessChrome 160 | h2 | `t13d1518h2_8daaf6152771_4980c97edce0` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | JA4 differs from real chrome (+ext 0x12e0); `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen 800x600 (headless default); screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran |
| `requests` | python-requests/2.34.2 | http/1.1 | `t13d1812h1_85036bcba153_b26ce05bbdd6` | `-` | non-browser User-Agent `python-requests/2.34.2`; no JavaScript executed |
| `selenium-chrome-headed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | `navigator.webdriver` is true; window outer size 0x0 when the page script ran |
| `selenium-chrome-headless-fixed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran |
| `selenium-chrome-headless-ua-only` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | header list differs (-sec-ch-ua, -sec-ch-ua-mobile, -sec-ch-ua-platform); `navigator.userAgentData.brands` empty; window outer size 0x0 when the page script ran |
| `selenium-chrome-headless` | HeadlessChrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen 800x600 (headless default); screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran |
| `seleniumbase-cdp-headed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran |
| `seleniumbase-cdp-headless` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran |
| `seleniumbase-uc-headed` | Chrome 159 | h2 | `t13d1517h2_8daaf6152771_cb7bf5808d99` | `1:65536;2:0;4:6291456;6:262144\|15663105\|0\|m,a,s,p` | window outer size 0x0 when the page script ran |

## Before and after the fixes

Each fixed client is the client above with the changes in `clients/fixes.py` (and `clients/puppeteer/run.ts`). Both columns come from the same run.

| Fixed client | What changed | Differences before | Differences after |
|---|---|---|---|
| `selenium-chrome-headless-ua-only` | webdriver flag off; User-Agent string overridden over CDP, no Client Hints | `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen 800x600 (headless default); screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran | header list differs (-sec-ch-ua, -sec-ch-ua-mobile, -sec-ch-ua-platform); `navigator.userAgentData.brands` empty; window outer size 0x0 when the page script ran |
| `selenium-chrome-headless-fixed` | webdriver flag off; 1920x1080 screen with taskbar; User-Agent and Client Hints overridden over CDP | `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen 800x600 (headless default); screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran | window outer size 0x0 when the page script ran |
| `playwright-chrome-headless-fixed` | webdriver flag off; 1920x1080 screen with taskbar, no viewport emulation; User-Agent and Client Hints overridden over CDP | `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran | window outer size 0x0 when the page script ran |
| `puppeteer-headless-fixed` | installed Chrome (`channel: "chrome"`); webdriver flag off; 1920x1080 screen with taskbar, no viewport emulation; User-Agent and Client Hints overridden | JA4 differs from real chrome (+ext 0x12e0); `HeadlessChrome` in User-Agent; `navigator.webdriver` is true; screen 800x600 (headless default); screen has no taskbar area (available size = full size); window outer size 0x0 when the page script ran | window outer size 0x0 when the page script ran (1 of 3 runs) |

Raw data for each client (full ClientHello, HTTP/2 frames, headers and JavaScript signals) is in `results/raw/run-<n>/<client>.json`.
