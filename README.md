# fingerprint-lab

[![CI](https://github.com/Pauloh7/fingerprint-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Pauloh7/fingerprint-lab/actions/workflows/ci.yml)

*[Leia em português](README.pt-BR.md)*

Selenium's headless Chrome says `HeadlessChrome` in its User-Agent. Change only that text and the word is gone, but Chrome
stops sending three headers that the real one always sent. **The fix creates a new difference.**

This lab finds that kind of thing. It measures what a scraping client reveals in five layers and compares it with a
browser opened by hand.

**[See the results](https://pauloh7.github.io/fingerprint-lab/)**

[<picture><source media="(prefers-color-scheme: dark)" srcset="docs/layers-dark.svg"><img src="docs/layers-light.svg" alt="Nine tools and the layers in which each one differs from a real browser. Selenium with only the User-Agent fixed no longer differs in the User-Agent, but now differs in the headers."></picture>](https://pauloh7.github.io/fingerprint-lab/)

*Nine of the 23 clients, measured three times on 2026-12-26 against Chrome 159 and Firefox 162.*

## What it found

- **curl_cffi matches the browsers in TLS and HTTP/2.** As Chrome, what gave it away was above that: an extra
  `cache-control` header and a User-Agent that says macOS on a Windows machine.
- **The browser that comes with a tool is not the browser people use.** The ones from Playwright and Puppeteer differ from
  the installed Chrome and Firefox already in TLS. Opening the installed Chrome solves it.
- **JavaScript gives most automation away.** Playwright, Selenium and Puppeteer had `navigator.webdriver` true. nodriver,
  SeleniumBase and Camoufox did not.
- **A full fix is possible, except for one thing.** With all the fixes, the only difference left in Selenium, Playwright and
  Puppeteer was a window of size 0×0 when the page loads. Its cause is still unknown.

[All the findings](docs/findings.md) · [Table with every fingerprint](results/RESULTS.md)

## How it measures

1. A local HTTPS server reads the first bytes of each connection, before the TLS handshake, and then the HTTP/2 frames and headers.
2. The page it serves runs a script that reports what JavaScript sees.
3. Each client is compared with the real browser of its family, opened by hand in the same run.
4. Everything runs three times. A difference that shows up in only some of the runs is marked as such.

To check the server itself, five clients also go to [tls.peet.ws](https://tls.peet.ws), an independent service. On
2026-12-26 all five got [the same JA4 and HTTP/2 fingerprints](results/validation/peet_comparison.json) in both.

## Run it

```bash
pip install -e ".[clients,dev]"
python clients/run_clients.py --only requests curl_cffi-chrome chrome-real
python scripts/report.py
```

All the clients need a few more installs: see [how it works](docs/how-it-works.md#run-it).

## Limits

- **"No difference" does not mean undetectable.** It means these checks found none. No anti-bot product was tested.
- One Windows machine. Other versions, systems and graphics cards can change the results.
- HTTP/3, TCP, canvas, audio and mouse movement are not measured.
- Everything runs against `localhost`. Nothing here targets or bypasses a third-party site.

[sensor-readout](https://github.com/Pauloh7/sensor-readout) looks at the other side: what a bot-detection script reads.

## License

[MIT](LICENSE)
