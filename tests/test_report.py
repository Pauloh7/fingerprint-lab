"""The report's JavaScript and consistency checks, on hand-built records."""

import copy

from scripts.report import flags, sec_ch_ua

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
)
BRANDS = [{"brand": "Google Chrome", "version": "159"}, {"brand": "Chromium", "version": "159"}]
BASE = {
    "connection": {"tls": {"ja4": "t13d1517h2_x_y", "ja4_r": "t13d1517h2_1301_0000_0403"}, "http2": None},
    "request": {"headers": [["sec-ch-ua", sec_ch_ua(BRANDS)], ["user-agent", UA]]},
    "browser": {
        "user_agent": UA,
        "webdriver": False,
        "user_agent_data": {"brands": BRANDS},
        "screen": {"width": 1920, "height": 1080, "avail_width": 1920, "avail_height": 1040},
        "window": {"inner": [1904, 945], "outer": [1920, 1040]},
        "plugins": 5,
        "window_chrome": "object",
    },
}


def check(mutate) -> list[str]:
    record = copy.deepcopy(BASE)
    mutate(record)
    return flags("client", record, BASE, "Win32")


def test_identical_record_has_no_differences():
    assert check(lambda r: None) == []


def test_sec_ch_ua_must_match_user_agent_data():
    def mutate(r):
        r["browser"]["user_agent_data"]["brands"] = [{"brand": "HeadlessChrome", "version": "159"}]

    assert "`sec-ch-ua` header differs from userAgentData brands" in check(mutate)


def test_empty_brands_and_js_user_agent_mismatch():
    def mutate(r):
        r["browser"]["user_agent_data"]["brands"] = []
        r["browser"]["user_agent"] = UA.replace("Chrome/", "HeadlessChrome/")

    found = check(mutate)
    assert "`navigator.userAgentData.brands` empty" in found
    assert "`navigator.userAgent` differs from the User-Agent header" in found


def test_headless_screen_and_window():
    def mutate(r):
        r["browser"]["screen"] = {"width": 800, "height": 600, "avail_width": 800, "avail_height": 600}
        r["browser"]["window"] = {"inner": [764, 485], "outer": [0, 0]}

    found = check(mutate)
    assert "screen 800x600 (headless default)" in found
    assert "screen has no taskbar area (available size = full size)" in found
    assert "window outer size 0x0 when the page script ran" in found


def test_inner_window_larger_than_outer():
    def mutate(r):
        r["browser"]["window"] = {"inner": [800, 600], "outer": [780, 580]}

    assert check(mutate) == ["window inner size larger than outer size"]
