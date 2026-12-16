"""Fixes applied by the ``*-fixed`` clients, kept apart so they can be tested.

Each fix targets one layer the report flagged:

- network (TLS and HTTP/2): use the installed Google Chrome instead of a bundled
  Chromium. This is a launch option, so there is nothing to code here.
- ``navigator.webdriver``: launch with ``--disable-blink-features=AutomationControlled``
  and without ``--enable-automation`` (see ``AUTOMATION_ARGS``).
- headless screen: ``SCREEN_ARGS``.
- "HeadlessChrome" in the User-Agent: override it over CDP with
  ``Network.setUserAgentOverride``, and send the Client Hints the browser itself
  reports (``ua_override``), so the header, ``navigator.userAgent``,
  ``sec-ch-ua`` and ``navigator.userAgentData`` keep telling the same story.
"""

from __future__ import annotations

AUTOMATION_ARGS = ["--disable-blink-features=AutomationControlled"]

# Headless Chrome reports an 800x600 screen with no taskbar. --screen-info gives
# it a 1920x1080 screen with a 40 px taskbar, and the window fills the work area.
# Playwright and Puppeteer must also stop emulating their own viewport.
SCREEN_ARGS = ["--screen-info={0,0 1920x1080 workAreaBottom=40}", "--window-size=1920,1040"]

# Runs in the page; returns what the browser says about itself before any override.
# navigator.userAgentData only exists in a secure context, and the automation
# tools' starting about:blank page did not have it. The clients therefore read it
# on a second lab server (PROBE_PORT): another port means another connection, so
# the measured connection on the main port is not reused or resumed.
PROBE_PORT = 8444
BROWSER_INFO_JS = """
async () => {
  const d = navigator.userAgentData;
  const high = await d.getHighEntropyValues(
    ["architecture", "bitness", "fullVersionList", "model", "platformVersion", "wow64"]);
  return {
    user_agent: navigator.userAgent,
    platform: navigator.platform,
    uad: {...high, brands: d.brands, mobile: d.mobile, platform: d.platform},
  };
}
"""


def _brands(brands: list[dict]) -> list[dict]:
    return [
        {"brand": "Google Chrome" if b["brand"] == "HeadlessChrome" else b["brand"], "version": b["version"]}
        for b in brands
    ]


def ua_override(info: dict, with_metadata: bool = True) -> dict:
    """Parameters for CDP ``Network.setUserAgentOverride``.

    ``info`` is what ``BROWSER_INFO_JS`` returned. Without metadata only the
    User-Agent string changes; the report shows what that leaves inconsistent.
    """
    params: dict = {
        "userAgent": info["user_agent"].replace("HeadlessChrome/", "Chrome/"),
        "platform": info["platform"],
    }
    if with_metadata:
        uad = info["uad"]
        params["userAgentMetadata"] = {
            "brands": _brands(uad["brands"]),
            "fullVersionList": _brands(uad["fullVersionList"]),
            "platform": uad["platform"],
            "platformVersion": uad["platformVersion"],
            "architecture": uad["architecture"],
            "model": uad["model"],
            "mobile": uad["mobile"],
            "bitness": uad["bitness"],
            "wow64": uad.get("wow64", False),
        }
    return params
