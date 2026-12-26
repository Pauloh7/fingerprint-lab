"""Run every client against the lab server and store what the server saw.

Each client opens https://localhost:<port>/?client=<name>. HTTP libraries only
fetch the page; browsers also run its JavaScript, which posts signals back.

Usage:
    python clients/run_clients.py              # all clients, once
    python clients/run_clients.py --runs 3     # all clients, three times (results/raw/run-1 ...)
    python clients/run_clients.py --only camoufox-headless chrome-real
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clients.fixes import AUTOMATION_ARGS, BROWSER_INFO_JS, PROBE_PORT, SCREEN_ARGS, ua_override  # noqa: E402
from fplab.server import start_in_thread  # noqa: E402

RAW = ROOT / "results" / "raw"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
PORT = 8443
capture_dir = RAW
"""Folder of the current run; set by ``run_all``."""


def url(client: str) -> str:
    return f"https://localhost:{PORT}/?client={client}"


def probe_url(client: str) -> str:
    """Page on the second server where fixed clients read their own Client Hints."""
    return f"https://localhost:{PROBE_PORT}/?client={client}"


def wait_for_signals(client: str, timeout: float = 30) -> bool:
    path = capture_dir / f"{client}.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            try:
                if json.loads(path.read_text(encoding="utf-8")).get("browser"):
                    return True
            except ValueError:
                pass
        time.sleep(0.2)
    return False


def stop_tree(proc: subprocess.Popen, profile: Path | str | None = None) -> None:
    """Stop a browser and every child process it spawned.

    Firefox re-launches itself on start, so its main process is not a child of
    ``proc``; it is found by the temporary profile path in its command line.
    """
    if os.name == "nt" and profile is not None:
        script = (
            # Never kill Firefox's updater.exe: it may be applying an update to
            # the installed browser, and stopping it midway can break the install.
            "Get-CimInstance Win32_Process | Where-Object { $_.Name -ne 'updater.exe' -and "
            "$_.CommandLine -like '*"
            + str(profile).replace("'", "''")
            + "*' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F | Out-Null }"
        )
        # Repeat: a browser that re-launches itself can appear a moment later.
        for _ in range(3):
            subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True)
            time.sleep(1.5)
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


# ---- HTTP libraries ----------------------------------------------------------
def run_requests(name: str) -> None:
    import requests

    requests.get(url(name), verify=False, timeout=20)


def run_httpx(name: str, http2: bool) -> None:
    import httpx

    with httpx.Client(http2=http2, verify=False, timeout=20) as client:
        client.get(url(name))


def run_curl_cffi(name: str, target: str) -> None:
    from curl_cffi import requests as curl_requests

    curl_requests.get(url(name), impersonate=target, verify=False, timeout=20)


# ---- Playwright / Camoufox ---------------------------------------------------
def run_playwright(name: str, browser: str, headless: bool, channel: str | None = None) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        launcher = getattr(p, browser)
        kwargs = {"headless": headless}
        if channel:
            kwargs["channel"] = channel
        b = launcher.launch(**kwargs)
        page = b.new_context(ignore_https_errors=True).new_page()
        page.goto(url(name))
        page.wait_for_function("document.title === 'done'", timeout=30000)
        b.close()


def run_playwright_fixed(name: str) -> None:
    """Installed Chrome, headless, with the webdriver flag, screen and UA/Client Hints fixed."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(
            channel="chrome", headless=True, args=AUTOMATION_ARGS + SCREEN_ARGS,
            ignore_default_args=["--enable-automation"],
        )
        page = b.new_context(ignore_https_errors=True, no_viewport=True).new_page()
        page.goto(probe_url(name))
        info = page.evaluate(BROWSER_INFO_JS)
        page.context.new_cdp_session(page).send("Network.setUserAgentOverride", ua_override(info))
        page.goto(url(name))
        page.wait_for_function("document.title === 'done'", timeout=30000)
        b.close()


def run_camoufox(name: str, headless: bool) -> None:
    from camoufox.sync_api import Camoufox

    with Camoufox(headless=headless) as b:
        page = b.new_page(ignore_https_errors=True)
        page.goto(url(name))
        page.wait_for_function("document.title === 'done'", timeout=30000)


# ---- Selenium / nodriver -----------------------------------------------------
def run_selenium(name: str, headless: bool, fix: str | None = None) -> None:
    """``fix``: None, "ua-only" (webdriver flag off, UA string only) or "full"."""
    from selenium import webdriver

    opts = webdriver.ChromeOptions()
    opts.add_argument("--ignore-certificate-errors")
    if headless:
        opts.add_argument("--headless=new")
    if fix:
        for arg in AUTOMATION_ARGS + (SCREEN_ARGS if headless else []):
            opts.add_argument(arg)
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    driver = webdriver.Chrome(options=opts)
    try:
        if fix:
            driver.get(probe_url(name))
            info = driver.execute_script(f"return ({BROWSER_INFO_JS})();")
            driver.execute_cdp_cmd(
                "Network.setUserAgentOverride", ua_override(info, with_metadata=fix == "full")
            )
        driver.get(url(name))
        if not wait_for_signals(name):
            raise TimeoutError("page did not post signals")
    finally:
        driver.quit()


def run_seleniumbase(name: str, mode: str, headless: bool = False) -> None:
    """SeleniumBase with its own defaults; only the lab's certificate is accepted.

    ``mode``: "uc" (UC Mode: chromedriver disconnects while the page loads) or
    "cdp" (CDP Mode: UC Mode, then the page is driven over CDP only).
    """
    from seleniumbase import SB, Driver

    if mode == "uc":
        driver = Driver(uc=True, headless=headless, chromium_arg="--ignore-certificate-errors")
        try:
            driver.uc_open_with_reconnect(url(name), 4)
            if not wait_for_signals(name):
                raise TimeoutError("page did not post signals")
        finally:
            driver.quit()
        return
    with SB(uc=True, headless=headless, chromium_arg="--ignore-certificate-errors") as sb:
        sb.activate_cdp_mode(url(name))
        if not wait_for_signals(name):
            raise TimeoutError("page did not post signals")


def run_nodriver(name: str, headless: bool) -> None:
    import nodriver as uc

    async def main() -> None:
        browser = await uc.start(
            headless=headless, browser_args=["--ignore-certificate-errors"]
        )
        try:
            await browser.get(url(name))
            for _ in range(150):
                if wait_for_signals(name, timeout=0.2):
                    return
                await asyncio.sleep(0.2)
            raise TimeoutError("page did not post signals")
        finally:
            browser.stop()

    uc.loop().run_until_complete(main())


# ---- Puppeteer (TypeScript) --------------------------------------------------
def run_puppeteer(name: str, mode: str) -> None:
    """``mode``: "headless", "headed" or "fixed" (see run.ts)."""
    folder = ROOT / "clients" / "puppeteer"
    npx = shutil.which("npx") or "npx"
    subprocess.run(
        [npx, "tsx", "run.ts", url(name), mode, probe_url(name)],
        cwd=folder, check=True, timeout=120, shell=os.name == "nt",
    )


# ---- Baseline: a real Chrome, no automation at all ---------------------------
def run_chrome_real(name: str) -> None:
    """Launch the installed Google Chrome with a fresh profile and no driver.

    --ignore-certificate-errors only lets it accept the lab's self-signed
    certificate; it does not change the TLS ClientHello or HTTP/2 frames.
    """
    profile = tempfile.mkdtemp(prefix="fplab-chrome-")
    proc = subprocess.Popen(
        [
            str(CHROME),
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--ignore-certificate-errors",
            url(name),
        ]
    )
    try:
        if not wait_for_signals(name, timeout=40):
            raise TimeoutError("page did not post signals")
    finally:
        stop_tree(proc, profile)
        shutil.rmtree(profile, ignore_errors=True)


FIREFOX = Path(r"C:\Program Files\Mozilla Firefox\firefox.exe")
FIREFOX_PREFS = {
    "browser.shell.checkDefaultBrowser": False,
    "browser.aboutwelcome.enabled": False,
    "browser.startup.homepage_override.mstone": "ignore",
    "datareporting.policy.dataSubmissionEnabled": False,
    "toolkit.telemetry.reportingpolicy.firstRun": False,
    "trailhead.firstrun.didSeeAboutWelcome": True,
}


def run_firefox_real(name: str) -> None:
    """Launch the installed Firefox with a fresh profile and no driver.

    Firefox has no flag to skip certificate checks, so the profile gets a
    certificate override for the lab's self-signed certificate (the same entry
    Firefox writes when a user clicks "Accept the risk").
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    cert = x509.load_pem_x509_certificate((ROOT / "certs" / "localhost.pem").read_bytes())
    fp = cert.fingerprint(hashes.SHA256()).hex().upper()
    fp = ":".join(fp[i : i + 2] for i in range(0, len(fp), 2))
    profile = Path(tempfile.mkdtemp(prefix="fplab-firefox-"))
    (profile / "cert_override.txt").write_text(
        "# PSM Certificate Override Settings file\n"
        "# This is a generated file!  Do not edit.\n"
        f"localhost:{PORT}:\tOID.2.16.840.1.101.3.4.2.1\t{fp}\t\n",
        encoding="utf-8",
    )
    (profile / "user.js").write_text(
        "".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in FIREFOX_PREFS.items()),
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [str(FIREFOX), "-profile", str(profile), "-no-remote", "-new-instance", url(name)]
    )
    try:
        if not wait_for_signals(name, timeout=40):
            raise TimeoutError("page did not post signals")
    finally:
        stop_tree(proc, profile)
        shutil.rmtree(profile, ignore_errors=True)


CLIENTS = {
    "chrome-real": run_chrome_real,
    "firefox-real": run_firefox_real,
    "requests": run_requests,
    "httpx-http1": lambda n: run_httpx(n, http2=False),
    "httpx-http2": lambda n: run_httpx(n, http2=True),
    "curl_cffi-chrome": lambda n: run_curl_cffi(n, "chrome"),
    "curl_cffi-firefox": lambda n: run_curl_cffi(n, "firefox"),
    "playwright-chromium-headless-shell": lambda n: run_playwright(n, "chromium", True),
    "playwright-chromium-new-headless": lambda n: run_playwright(n, "chromium", True, "chromium"),
    "playwright-chromium-headed": lambda n: run_playwright(n, "chromium", False),
    "playwright-chrome-headless": lambda n: run_playwright(n, "chromium", True, "chrome"),
    "playwright-firefox-headless": lambda n: run_playwright(n, "firefox", True),
    "camoufox-headless": lambda n: run_camoufox(n, True),
    "selenium-chrome-headless": lambda n: run_selenium(n, True),
    "selenium-chrome-headed": lambda n: run_selenium(n, False),
    "seleniumbase-uc-headed": lambda n: run_seleniumbase(n, "uc"),
    "seleniumbase-cdp-headed": lambda n: run_seleniumbase(n, "cdp"),
    "seleniumbase-cdp-headless": lambda n: run_seleniumbase(n, "cdp", headless=True),
    "nodriver-headed": lambda n: run_nodriver(n, False),
    "nodriver-headless": lambda n: run_nodriver(n, True),
    "puppeteer-headless": lambda n: run_puppeteer(n, "headless"),
    # The same clients with fixes applied (clients/fixes.py); report.py pairs them.
    "selenium-chrome-headless-ua-only": lambda n: run_selenium(n, True, fix="ua-only"),
    "selenium-chrome-headless-fixed": lambda n: run_selenium(n, True, fix="full"),
    "playwright-chrome-headless-fixed": run_playwright_fixed,
    "puppeteer-headless-fixed": lambda n: run_puppeteer(n, "fixed"),
}


def run_all(names: list[str], server, folder: Path) -> int:
    """Run the clients once, storing the captures in ``folder``. Returns how many failed."""
    global capture_dir
    capture_dir = folder
    folder.mkdir(parents=True, exist_ok=True)
    server.store.out_dir = folder
    failures = 0
    for name in names:
        capture, error_file = folder / f"{name}.json", folder / f"{name}.error.txt"
        # An old capture would pass for the new one, and the browser would be closed before loading the page.
        capture.unlink(missing_ok=True)
        error_file.unlink(missing_ok=True)
        started = time.monotonic()
        try:
            CLIENTS[name](name)
            if not capture.exists():
                raise RuntimeError("the client finished without reaching the server")
            print(f"ok    {name} ({time.monotonic() - started:.1f}s)", flush=True)
        except Exception:  # noqa: BLE001 - record and keep going with other clients
            failures += 1
            error_file.write_text(traceback.format_exc(), encoding="utf-8")
            print(f"FAIL  {name}: see {error_file.relative_to(ROOT)}", flush=True)
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", help="client names to run")
    parser.add_argument("--runs", type=int, default=1, help="times to run the whole list (default 1)")
    args = parser.parse_args()
    names = args.only or list(CLIENTS)
    unknown = set(names) - set(CLIENTS)
    if unknown:
        parser.error(f"unknown clients: {sorted(unknown)}")

    server = start_in_thread(PORT, out_dir=RAW)
    probe = start_in_thread(PROBE_PORT, out_dir=RAW / "_probe")  # kept out of the report
    time.sleep(0.3)
    failures = 0
    for number in range(1, args.runs + 1):
        print(f"run {number} of {args.runs}", flush=True)
        failures += run_all(names, server, RAW / f"run-{number}")
    server.shutdown()
    probe.shutdown()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
