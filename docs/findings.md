# Findings

[Back to the README](../README.md) · [Leia em português](findings.pt-BR.md)

Three runs on 2026-12-26, on Windows 11, against Google Chrome 159 and Firefox 162 opened by hand. What follows was the same in the three runs, unless it says otherwise. The table is in [`results/RESULTS.md`](../results/RESULTS.md).

## Network

1. **Driving the installed Chrome keeps its network fingerprint.** nodriver, Selenium, SeleniumBase and Playwright with `channel="chrome"` had the same JA4, HTTP/2 fingerprint and header order as Chrome opened by hand.
2. **Bundled browsers differ in TLS.** Playwright's Chromium 151 lacked extension `0xca34`, Puppeteer's Chrome 160 sent an extra extension `0x12e0`, and Playwright's Firefox 153 offered an extra cipher, `0xc00a`. They are also other versions than the installed browsers, and I did not test whether the difference comes from the version or from the build.
3. **curl_cffi matches in TLS and HTTP/2.** Its `chrome` target differed in the headers (an extra `cache-control`) and in the User-Agent, which says Chrome 154 on macOS. Its `firefox` target had no difference.
4. **`requests` and `httpx` match neither browser.** JA4, header list and User-Agent are different. `httpx` over HTTP/2 also sends SETTINGS that match neither.

## JavaScript

5. **`navigator.webdriver` was true** for Playwright, Selenium (with a window too) and Puppeteer, and false for nodriver, SeleniumBase and Camoufox.
6. **Headless shows in the screen.** Selenium, nodriver and Puppeteer reported 800×600, and Playwright with the installed Chrome reported its 1280×720 viewport. None of them had room for a taskbar, which the real Chrome on this machine had.
7. **Playwright's default headless mode had the most differences**, ten: `HeadlessChrome` also in the client hints, software WebGL, 0 plugins, no `window.chrome`, no `accept-language` header, and `Notification.permission` "denied" while the Permissions API said "prompt", among others.
8. **Camoufox changes its identity at each launch.** In two of the three runs it said it was a Mac, on a Windows machine. Its JA4 and HTTP/2 fingerprint matched the real Firefox every time.
9. **The window often has size 0 when the page loads.** `window.outerWidth` and `outerHeight` were 0 in most automated Chrome clients, with a window included, and never in Chrome opened by hand. It is not stable: the fixed Puppeteer client had it in one of the three runs, and nodriver with a window had it in all three but not in the run of 2026-12-16. I did not find the cause.

## Fixes

10. **A half fix creates a new difference.** Overriding only the User-Agent string over CDP removed `HeadlessChrome`, but Chrome stopped sending `sec-ch-ua`, `sec-ch-ua-mobile` and `sec-ch-ua-platform`, and `navigator.userAgentData.brands` came back empty. Passing the Client Hints with the override (`userAgentMetadata`) keeps everything in agreement.
11. **The full fixes left at most one difference**, the window of finding 9. Before them, headless Selenium, Playwright and Puppeteer had four to six each. [What each fix does](how-it-works.md#the-fixes).
12. **SeleniumBase already does most of this.** Its UC Mode and CDP Mode had only the window of finding 9. In headless, CDP Mode reported a plain `Chrome` User-Agent and a 1920×1080 screen with a taskbar area.

## Compared with 2026-12-16

The first measurement was a single run, ten days before, with the same browsers and nearly the same library versions. 22 of the 25 clients had the same result. The other three changed in what varies between runs: the system Camoufox says it is, and the window of finding 9 in nodriver with a window and in the fixed Puppeteer.
