from datetime import date, timedelta

import pytest

from opscenter.metrics import Day, Metrics, display, render


def test_display_and_render():
    assert display(63, "tickets") == "63" and display(3.041, "x") == "3.0x" and display(0.654, "rate") == "65%"
    assert render(0.4123, "rate") == ("41", "41.2") and render(3.0, "x") == ("3.0", "3.00")


def synthetic(volumes):
    """day -> {'t': Day} with a given volume per day and 1 SLA miss per 10 tickets."""
    start = date(2026, 1, 5)
    days = {}
    for k, v in enumerate(volumes):
        if v is None:
            continue
        d = Day(volume=v, misses=v // 10)
        d.tags["a"] = v
        days[start + timedelta(k)] = {"t": d}
    return days, start, start + timedelta(len(volumes) - 1)


def test_spike_is_flagged_and_a_gap_is_a_gap():
    vols = [40] * 35 + [120] + [40] * 3 + [None] + [40]
    days, s, e = synthetic(vols)
    m = Metrics(days, ("t",), s, e)
    flagged = {a["date"] for a in m.anomalies if a["metric"] == "volume"}
    assert (s + timedelta(35)).isoformat() in flagged
    assert m.gaps == {s + timedelta(39)}
    assert not any(a["date"] == (s + timedelta(39)).isoformat() for a in m.anomalies)


def test_poisson_noise_is_not_an_anomaly():
    vols = [9, 8, 10, 9, 11, 8, 9] * 6 + [15]          # +6 on ~9 is noise for counts this small
    days, s, e = synthetic(vols)
    assert Metrics(days, ("t",), s, e).anomalies == []


def test_flagged_days_stay_out_of_later_baselines_and_persisting_problems_stay_flagged():
    vols = [40] * 30 + [120] * 30                            # long enough that no clean days remain in the window
    days, s, e = synthetic(vols)
    m = Metrics(days, ("t",), s, e)
    flagged = sorted(a["date"] for a in m.anomalies if a["metric"] == "volume")
    assert len(flagged) == 30                                # every day of the persistent spike, not just the first
    assert "carried forward" in m.baseline_source("t", "volume", e)


def test_baseline_compares_like_with_like():
    days, s, e = synthetic([40, 40, 40, 40, 40, 15, 15] * 6)  # weekends are quiet by design
    m = Metrics(days, ("t",), s, e)
    assert m.anomalies == []
    sat = s + timedelta(40)
    assert sat.weekday() == 5 and abs(m.baseline("t", "volume", sat)[0] - 15) < 1


def test_facts_are_pure_and_order_independent(cc_session):
    m = cc_session.metrics
    a = [(f.id, f.value) for f in m.facts_for(date(2026, 3, 22))]
    m.facts_for(date(2026, 4, 4))
    m.facts_for(date(2026, 1, 20))
    assert a == [(f.id, f.value) for f in m.facts_for(date(2026, 3, 22))]


def test_driver_found_for_the_billing_spike(cc_session):
    drivers = [f for f in cc_session.metrics.facts_for(date(2026, 3, 22)) if f.kind == "driver" and f.team == "billing"]
    assert drivers and drivers[0].metric == "tag:invoice-email" and drivers[0].value > 0.5


def test_gap_day_has_only_the_gap_fact(cc_session):
    facts = cc_session.metrics.facts_for(date(2026, 3, 29))
    assert [f.kind for f in facts] == ["gap"]
