import json
import re
import subprocess
import sys
import os
from datetime import date

import pytest

from opscenter.actions import ActionQueue, InvalidAction
from opscenter.briefing import CommandCenter, render
from opscenter.narrator import MockNarrator, facts_payload


def test_incident_briefing_is_fully_published(cc_session):
    b = cc_session.brief(date(2026, 3, 22))
    assert b["status"] == "PUBLISHED" and not b["rejected"]
    text = render(b)
    assert "63" in text and "invoice-email" in text and "{F" not in text


def test_lies_are_withheld_and_marked():
    class Liar(MockNarrator):
        def narrate(self, facts):
            d = super().narrate(facts)
            d["sections"]["what_changed"].append("Billing tickets surged to 300 yesterday [F1].")
            d["actions"].append({"anomaly_id": "billing.volume.2026-01-01", "team": "billing", "title": "x", "cites": ["F1"]})
            d["actions"].append({"anomaly_id": "billing.volume.2026-03-22", "team": "billing", "title": "y", "cites": ["F404"]})
            return d
    b = CommandCenter(narrator=Liar()).brief(date(2026, 3, 22))
    assert b["status"] == "PARTIAL"
    assert not any("300" in s for v in b["published"].values() for s in v)
    problems = [p for r in b["rejected"] for p in r["problems"]]
    assert any("not tied to a detected anomaly" in p for p in problems) and any("unknown facts" in p for p in problems)


def test_narrator_failure_publishes_nothing_invented():
    class Down:
        def narrate(self, facts):
            raise TimeoutError("model unavailable")
    b = CommandCenter(narrator=Down()).brief(date(2026, 3, 22))
    assert b["status"] == "NARRATOR_FAILED" and not any(b["published"].values()) and b["facts"]


def test_one_action_per_incident_over_the_whole_period():
    cc = CommandCenter()
    from datetime import timedelta
    from opscenter.datagen import DAYS, START
    for k in range(DAYS):
        cc.brief(START + timedelta(k))
    kinds = sorted(a["anomaly_id"].rsplit(".", 1)[0] for a in cc.actions.all())
    assert kinds == ["billing.volume", "ingest.gap", "technical.sla_miss_rate"]
    assert cc.actions.tracker() == []


def test_actions_need_exactly_one_approval(tmp_path):
    q = ActionQueue(str(tmp_path / "a.db"))
    a = q.propose({"anomaly_id": "billing.volume.2026-03-21", "team": "billing", "title": "Look", "cites": ["F1"]})
    assert q.propose({"anomaly_id": "billing.volume.2026-03-24", "team": "billing", "title": "Look", "cites": ["F1"]}) is None
    assert q.approve(a, "mgr") == f"OPS-{100 + a}"
    with pytest.raises(InvalidAction):
        q.approve(a, "mgr2")
    assert ActionQueue(str(tmp_path / "a.db")).tracker() == [f"OPS-{100 + a}"]     # survives restart


def test_rejected_action_does_not_block_a_new_one():
    q = ActionQueue()
    a = q.propose({"anomaly_id": "t.volume.2026-03-01", "team": "t", "title": "x", "cites": ["F1"]})
    q.reject(a, "mgr")
    assert q.propose({"anomaly_id": "t.volume.2026-03-02", "team": "t", "title": "x", "cites": ["F1"]}) is not None


def test_model_sees_facts_only(cc_session):
    payload = json.dumps(facts_payload(cc_session.metrics.facts_for(date(2026, 3, 22))))
    assert not re.search(r"T\d{6}", payload) and "first_response_min" not in payload


def test_sample_data_is_reproducible(tmp_path):
    from opscenter import datagen
    import filecmp
    datagen.write(datagen.build(), str(tmp_path))
    for name in ("tickets.csv", "gold.json"):
        assert filecmp.cmp(tmp_path / name, os.path.join(datagen.ROOT, name), shallow=False)


def test_eval_gates_pass():
    r = subprocess.run([sys.executable, "eval.py"], capture_output=True, text=True,
                       cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert r.returncode == 0, r.stdout[-2000:]
