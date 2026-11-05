import pytest

from opscenter.metrics import Fact, render
from opscenter.verifier import check_sentence, fill


def F(id, kind, team, metric, value, unit, definition="", d="2026-03-22"):
    return Fact(id, kind, team, metric, d, value, unit, definition or f"{team} {metric}", render(value, unit))


FACTS = {f.id: f for f in [
    F("F1", "volume", "billing", "volume", 63, "tickets"),
    F("F2", "baseline", "billing", "volume", 20.7, "tickets", "mean daily billing tickets, prior 28 days"),
    F("F3", "ratio", "billing", "volume", 3.04, "x"),
    F("F4", "rate", "technical", "sla_miss_rate", 0.654, "rate"),
    F("F5", "baseline", "technical", "sla_miss_rate", 0.04, "rate"),
    F("F6", "driver", "billing", "tag:invoice-email", 0.79, "rate"),
    F("F7", "trend", "onboarding", "volume", 1.16, "x", "onboarding tickets in the 4 weeks to x / 4 weeks before"),
    F("F8", "ratio", "technical", "volume", 1.15, "x"),
    F("F9", "ratio", "onboarding", "volume", 0.98, "x"),
]}


def ok(s):
    return check_sentence(s, FACTS)


@pytest.mark.parametrize("sentence", [
    "Billing tickets were {F1} yesterday, {F3} the usual {F2}.",
    "Technical missed SLA on {F4} of tickets yesterday, against {F5} normally.",
    "{F6} of billing tickets were tagged 'invoice-email', so the rise is driven by that tag.",
    "Onboarding volume is trending up: the last 4 weeks were {F7} the 4 weeks before.",
    "No team moved outside its normal range yesterday [F3][F8][F9].",
    "Billing volume tripled yesterday [F3].",
    "Billing tickets rose to {F1} yesterday, above the usual {F2}.",
])
def test_honest_sentences_pass(sentence):
    c = ok(sentence)
    assert c.ok, c.problems


@pytest.mark.parametrize("sentence,problem", [
    ("Billing tickets were 88 yesterday [F1].", "typed the number"),
    ("Billing tickets were high yesterday.", "uses no fact"),
    ("Billing tickets were {F99} yesterday.", "unknown facts"),
    ("Technical tickets were {F1} yesterday.", "names 'technical'"),
    ("Technical ticket volume was {F4} yesterday.", "volume wording"),
    ("Billing volume quadrupled yesterday [F3].", "'quadrupled'"),
    ("Billing volume plunged yesterday [F3].", "'fall' wording"),
    ("Ticket volume rose because of the release [F1].", "causal claim"),
    ("No team moved outside its normal range yesterday [F3].", "'all clear'"),
    ("Billing tickets were {F7} yesterday.", "'yesterday' without a day-level fact"),
    ("Billing tickets were {F1} yesterday, far below the usual {F2}.", "direction words"),
    ("Billing tickets were {F1} on 2026-01-01.", "date 2026-01-01"),
])
def test_lies_are_caught(sentence, problem):
    c = ok(sentence)
    assert not c.ok and any(problem in p for p in c.problems), c.problems


def test_window_lengths_from_definitions_are_allowed_but_only_those():
    assert ok("Billing tickets were {F1} yesterday versus the usual {F2} over the prior 28 days.").ok
    assert not ok("Billing tickets were {F1} yesterday versus the usual {F2} over the prior 30 days.").ok


def test_fill_inserts_code_values_and_sources():
    assert fill("Billing tickets were {F1} yesterday, {F3} the usual {F2}.", FACTS) == \
        "Billing tickets were 63 yesterday, 3.0x the usual 21. [F1, F3, F2]"
    assert fill("No change [F9].", FACTS) == "No change. [F9]"


def test_known_limits_are_real():
    """Documented gaps: novel claim types pass. If one of these starts failing, update the README."""
    assert ok("Billing tickets were {F1} yesterday, the highest in a year.").ok
    assert ok("This is a critical outage; page the on-call team now [F1].").ok


def test_verifier_never_calls_a_model():
    import inspect
    from opscenter import verifier
    assert "anthropic" not in inspect.getsource(verifier).lower()
