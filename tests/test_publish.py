"""What goes to the public page, on hand-built runs."""

import copy
import json

import pytest

from clients.run_clients import CLIENTS
from scripts import publish, report
from scripts.publish import GROUPS, IN_IMAGE, describe, layer_of, layers_svg, render, state
from tests.test_report import BASE


def runs_of(*mutations):
    """One run for each mutation of the client, all with the same baselines."""
    out = []
    for mutate in mutations:
        base, client = copy.deepcopy(BASE), copy.deepcopy(BASE)
        base["browser"]["platform"] = "Win32"
        mutate(client)
        firefox = copy.deepcopy(base)
        firefox["connection"]["tls"]["ja4"] = "firefox"
        out.append({"chrome-real": base, "firefox-real": firefox, "client": client})
    return out


def webdriver(r):
    r["browser"]["webdriver"] = True


def nothing(r):
    pass


def test_every_client_has_a_group_and_every_image_row_exists():
    assert sorted(n for g in GROUPS.values() for n in g) == sorted(set(CLIENTS) - set(report.BASELINES.values()))
    assert set(IN_IMAGE) <= set(CLIENTS)


def test_difference_in_some_runs_is_not_shown_as_always():
    always = describe("client", runs_of(webdriver, webdriver))
    once = describe("client", runs_of(webdriver, nothing))
    never = describe("client", runs_of(nothing, nothing))
    assert [state(c, "javascript") for c in (always, once, never)] == ["differs", "sometimes", "same"]
    assert once["layers"]["javascript"] == [{"text": "`navigator.webdriver` is true", "runs": 1}]


def test_library_that_is_no_browser_is_compared_with_both():
    def library(r):
        r["request"]["headers"] = [["user-agent", "python-requests/2"]]
        r["connection"]["tls"]["ja4"] = "python"
        r["browser"] = None

    c = describe("client", runs_of(library))
    states = {layer: state(c, layer) for layer in publish.LAYERS}
    assert states == {"tls": "differs", "http2": "none", "headers": "differs", "user_agent": "differs", "javascript": "none"}
    assert c["layers"]["http2"] == []  # HTTP/1.1 only: nothing to list either


@pytest.mark.parametrize("flag, layer", [
    ("JA4 differs from real chrome (+ext 0x12e0)", "tls"),
    ("HTTP/2 fingerprint differs from real chrome", "http2"),
    ("header list differs (-sec-ch-ua)", "headers"),
    ("`HeadlessChrome` in User-Agent", "user_agent"),
    ("`HeadlessChrome` in userAgentData brands", "javascript"),
    ("User-Agent claims macOS; host is Windows", "user_agent"),
    ("`sec-ch-ua` header differs from userAgentData brands", "javascript"),
])
def test_layer_of(flag, layer):
    assert layer_of(flag) == layer


def test_nothing_is_published_with_a_client_missing(monkeypatch):
    monkeypatch.setattr(publish, "load_runs", lambda: runs_of(nothing))
    with pytest.raises(SystemExit, match="not every client"):
        publish.collect()


def test_published_data_has_nothing_of_the_host():
    data = json.loads((publish.DOCS / "results.json").read_text(encoding="utf-8"))
    assert set(data) == {"measured_on", "runs", "browsers", "versions", "headers_lost_by_half_fix", "groups", "clients"}
    for client in data["clients"].values():
        assert set(client) == {"name", "claims", "runs", "ja4", "http2", "javascript", "layers", "states"}


def test_pages_and_images_are_the_ones_of_the_published_data():
    data = json.loads((publish.DOCS / "results.json").read_text(encoding="utf-8"))
    built = {"index.html": render(data, "en"), "pt.html": render(data, "pt-BR"),
             "layers-light.svg": layers_svg(data, "light"), "layers-dark.svg": layers_svg(data, "dark")}
    for name, text in built.items():
        assert (publish.DOCS / name).read_text(encoding="utf-8") == text, f"{name}: run scripts/publish.py"
