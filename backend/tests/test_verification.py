"""Verification and rounding: numbers shown together must add up, and product definitions are not 'unverified'.

Varied inputs on purpose: these guard the mechanism, not the specific questions that exposed it."""
import itertools
import re

import pytest

from app.agent.grounding import allowed_numbers, ungrounded
from app.agent.prompt import system_prompt, view_context
from app.agent.sources import merge, sources_for
from app.agent.tools import _IND, _RATE_BASIS, _shown, display, display_difference, rate_basis, run_tool, shown_ratio


def _val(s: str) -> float:
    return float(re.match(r"-?[\d,.]+", s).group().replace(",", ""))


def test_product_definitions_in_the_prompt_are_grounded():
    facts = [system_prompt(), view_context("en", "imperial", "strategic", [], [])]
    allowed = allowed_numbers([], [], facts)
    # the operational lens window is a product fact, not a data claim
    assert ungrounded("Operational status covers alerts in the next 72 hours.", allowed) == []
    # but a made-up data value still fails
    assert ungrounded("Its score is 87.3.", allowed) == ["87.3"]


@pytest.mark.parametrize("key", sorted(_IND))
@pytest.mark.parametrize("hi,lo", [(1.447, 1.184), (12.46, 3.04), (96.55, 0.04), (0.35, 0.25), (9.96, 9.94),
                                   (155.5, 12.5), (2.25, 2.15)])
def test_difference_equals_difference_of_shown_values(key, hi, lo):
    for system in ("imperial", "metric"):
        a, _, _ = _shown(key, hi, system)
        b, _, _ = _shown(key, lo, system)
        shown_hi, shown_lo = display(key, hi)[system], display(key, lo)[system]
        diff = display_difference(key, hi, lo)[system]
        assert _val(shown_hi) == a and _val(shown_lo) == b
        assert _val(diff) == pytest.approx(_val(shown_hi) - _val(shown_lo), abs=1e-9), (key, system, shown_hi, shown_lo, diff)
    ratio = shown_ratio(key, hi, lo)
    b = _shown(key, lo, "imperial")[0]
    if b > 0:
        assert ratio == round(_shown(key, hi, "imperial")[0] / b, 1)


@pytest.mark.parametrize("key", sorted(_RATE_BASIS))
@pytest.mark.parametrize("raw", [0.0, 0.13, 1.184, 1.447, 3.9])
def test_rates_carry_exact_counts(key, raw):
    b = rate_basis(key, raw)
    assert b["count"] == round(b["count"]) and b["count"] >= 0 and b["period"]


@pytest.mark.parametrize("pair", list(itertools.combinations(["MIA", "HOU", "BUF", "PHX", "DEN", "MSP"], 2)))
def test_compare_hubs_figures_add_up(pair):
    r, err, _ = run_tool("compare_hubs", {"hub_ids": list(pair), "lens": "strategic"})
    assert not err
    allowed = allowed_numbers([__import__("json").dumps(r)], [])
    for key, row in r["strategic"].items():
        s = row["scores"]
        if row.get("all_equal"):
            assert row["highest"] is None and round(s[pair[0]], 1) == round(s[pair[1]], 1)
            continue
        hi, lo = row["highest"], row["lowest"]
        assert row["difference_highest_minus_lowest"] == round(round(s[hi], 1) - round(s[lo], 1), 1), key
    for label, row in r["key_indicators"].items():
        if row.get("all_equal"):
            assert row["higher"] is None
            continue
        hi = row["higher"]
        lo = next(h for h in pair if h != hi)
        for system in ("imperial", "metric"):
            got = _val(row["difference"][system])
            want = _val(row["values"][hi][system]) - _val(row["values"][lo][system])
            assert got == pytest.approx(want, abs=1e-9), (label, system, row)
        # every figure an answer could quote from this result is allowed by the checker
        assert ungrounded(row["difference"]["imperial"], allowed) == []


def test_sources_name_datasets_and_records_for_each_tool():
    strat = sources_for("get_hub_risk", {"hub_id": "DEN", "lens": "strategic"}, {"hub": {"hub_id": "DEN"}})
    names = [s["name"] for s in strat]
    assert any("GHCN" in n for n in names) and any("HURDAT" in n for n in names)
    ghcn = next(s for s in strat if "GHCN" in s["name"])
    assert ghcn["records"] and all(r["url"].startswith("https://www.ncei.noaa.gov/") for r in ghcn["records"])
    op = sources_for("get_active_alerts", {"hub_ids": ["MIA"]}, {"alerts": []})
    assert op[0]["records"][0]["url"].startswith("https://forecast.weather.gov/")
    storms = sources_for("get_storm_history", {"hub_id": "TPA"}, {"hub_id": "TPA", "storms": [{"year": 2022}, {"year": 1955}]})
    assert [r["label"] for r in storms[0]["records"]] == ["NHC storm reports, 2022 season"]
    merged = merge(strat + sources_for("get_hub_risk", {"hub_id": "MIA", "lens": "strategic"}, {}))
    assert len({m["name"] for m in merged}) == len(merged)
    assert sum("Miami" in r["label"] for m in merged for r in m.get("records", [])) >= 1


def test_tool_results_carry_compact_sources():
    r, err, _ = run_tool("get_hub_risk", {"hub_id": "BUF", "lens": "strategic"})
    assert not err and r["sources"] and all(set(s) == {"name", "period"} for s in r["sources"])
