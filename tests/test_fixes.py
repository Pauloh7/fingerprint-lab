from clients.fixes import ua_override

BRANDS = [
    {"brand": "Google Chrome", "version": "159"},
    {"brand": "Not/A)Brand", "version": "8"},
    {"brand": "Chromium", "version": "159"},
]
INFO = {
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) HeadlessChrome/159.0.0.0 Safari/537.36",
    "platform": "Win32",
    "uad": {
        "brands": BRANDS,
        "fullVersionList": [{"brand": "HeadlessChrome", "version": "159.0.8154.60"}],
        "mobile": False,
        "platform": "Windows",
        "platformVersion": "19.0.0",
        "architecture": "x86",
        "model": "",
        "bitness": "64",
        "wow64": False,
    },
}


def test_user_agent_loses_headless():
    params = ua_override(INFO)
    assert "HeadlessChrome" not in params["userAgent"]
    assert "Chrome/159.0.0.0" in params["userAgent"]
    assert params["platform"] == "Win32"


def test_metadata_keeps_browser_values_and_renames_headless_brand():
    meta = ua_override(INFO)["userAgentMetadata"]
    assert meta["brands"] == BRANDS
    assert meta["fullVersionList"] == [{"brand": "Google Chrome", "version": "159.0.8154.60"}]
    assert (meta["platform"], meta["platformVersion"], meta["bitness"]) == ("Windows", "19.0.0", "64")


def test_ua_only_sends_no_metadata():
    assert "userAgentMetadata" not in ua_override(INFO, with_metadata=False)
