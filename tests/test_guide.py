"""v2.1: in-app guide, first-run tour and the "?" help under every chart. No network."""
import pandas as pd
import pytest

from desk import guide
from desk.app import build_app
from desk.state import Desk
from helpers import ASOF, SPOT, make_raw

TABS = {"market", "vol", "trade", "positions", "guide"}
GRAPHS = ["price-fig", "surface-fig", "smile-fig", "term-fig", "heat-fig", "payoff-fig",
          "pos-payoff-fig", "hedge-fig", "pnl-fig"]


def both_languages(text):
    return set(text) == {"en", "ru"} and all(isinstance(v, str) and len(v.strip()) > 20 for v in text.values())


def test_every_help_text_has_both_languages():
    assert len(guide.HELP) >= 15
    for key, entry in guide.HELP.items():
        assert both_languages(entry), key


def test_every_chart_has_a_help_entry():
    assert set(GRAPHS) <= set(guide.GRAPH_HELP)
    assert set(guide.GRAPH_HELP.values()) <= set(guide.HELP)


def test_tour_steps():
    assert 5 <= len(guide.TOUR) <= 12
    for step in guide.TOUR:
        assert step["tab"] in TABS
        assert both_languages(step["text"])
        assert set(step["title"]) == {"en", "ru"}
    assert guide.TOUR[0]["tab"] == "market"
    assert {s["tab"] for s in guide.TOUR} == TABS  # the tour walks through every tab


def test_guide_sections():
    for name in ("HOWTO", "THEORY"):
        sections = getattr(guide, name)
        assert len(sections) >= 4
        for section in sections:
            assert set(section["title"]) == {"en", "ru"} and both_languages(section["text"])
    theory = " ".join(s["text"]["en"] for s in guide.THEORY).lower()
    for word in ["call", "put", "strike", "implied volatility", "delta", "gamma", "theta", "vega", "hedg"]:
        assert word in theory, word


@pytest.mark.parametrize("step, action, expected", [
    (0, "next", 1), (1, "back", 0), (0, "back", 0), (3, "close", -1),
    (-1, "open", 0), (2, "open", 0), (None, "next", 1), (-1, "next", -1),
])
def test_tour_move(step, action, expected):
    assert guide.tour_move(step, action, 5) == expected


def test_tour_closes_after_the_last_step():
    assert guide.tour_move(4, "next", 5) == -1


@pytest.fixture
def layout_text(tmp_path):
    desk = Desk(tmp_path / "account.json",
                chain_fetch=lambda s, n: (make_raw(symbol=s), SPOT, ASOF, "REGULAR"),
                history_fetch=lambda s, p: pd.DataFrame({"date": [ASOF.date()], "close": [SPOT]}),
                track_fetch=lambda s, since: pd.DataFrame({"time": [], "price": []}),
                clock=lambda: ASOF)
    client = build_app(desk).server.test_client()
    return client.get("/_dash-layout").get_data(as_text=True)


def test_layout_has_guide_tour_and_language_switch(layout_text):
    for component_id in ["lang", "tour", "tour-step", "tour-next", "tour-back", "tour-close", "tour-open",
                         "hedge-fig", "pnl-fig"]:
        assert f'"{component_id}"' in layout_text, component_id
    assert '"value":"guide"' in layout_text.replace(" ", "")


def test_layout_shows_every_help_text(layout_text):
    for key in guide.HELP:
        assert f'"help-{key}"' in layout_text, key
