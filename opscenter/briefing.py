"""Morning briefing: compute facts -> narrate -> verify every sentence -> publish only what passed."""

import os
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from .actions import ActionQueue
from .datagen import DAYS, ROOT, START
from .metrics import Fact, Metrics, load
from .narrator import SECTIONS, MockNarrator, Narrator
from .verifier import check_sentence, fill

TEAMS = ("billing", "technical", "onboarding")


class CommandCenter:
    """Holds the metrics, a narrator and the action queue."""

    def __init__(self, narrator: Optional[Narrator] = None, actions: Optional[ActionQueue] = None,
                 tickets: str = os.path.join(ROOT, "tickets.csv"), start: date = START, days: int = DAYS) -> None:
        self.metrics = Metrics(load(tickets), TEAMS, start, start + timedelta(days - 1))
        self.narrator: Narrator = narrator or MockNarrator()
        self.actions = actions or ActionQueue()

    def brief(self, day: date) -> Dict[str, Any]:
        """Build the briefing about ``day``. Unverified sentences are never published."""
        facts = self.metrics.facts_for(day)
        by_id = {f.id: f for f in facts}
        try:
            draft = self.narrator.narrate(facts)
        except Exception as exc:                       # no narration: publish the facts, say so
            return {"day": day.isoformat(), "status": "NARRATOR_FAILED", "detail": str(exc),
                    "published": {s: [] for s in SECTIONS}, "rejected": [], "facts": facts, "actions": []}
        published: Dict[str, List[str]] = {s: [] for s in SECTIONS}
        rejected: List[Dict[str, Any]] = []
        for section in SECTIONS:
            for sentence in draft.get("sections", {}).get(section, []):
                c = check_sentence(sentence, by_id)
                if c.ok:
                    published[section].append(fill(sentence, by_id))
                else:
                    rejected.append({"section": section, "sentence": sentence, "problems": c.problems})
        queued = []
        for a in draft.get("actions", []):
            if not a.get("cites") or any(x not in by_id for x in a["cites"]):
                rejected.append({"section": "action", "sentence": a.get("title", ""), "problems": ["action cites unknown facts"]})
                continue
            if not (a.get("anomaly_id") in {f.anomaly_id for f in facts} or a.get("anomaly_id", "").startswith("ingest.gap.")):
                rejected.append({"section": "action", "sentence": a.get("title", ""), "problems": ["action is not tied to a detected anomaly"]})
                continue
            action_id = self.actions.propose(a)
            queued.append({"title": a["title"], "action_id": action_id, "deduplicated": action_id is None})
        status = "PUBLISHED" if not rejected else "PARTIAL"
        return {"day": day.isoformat(), "status": status, "published": published, "rejected": rejected,
                "facts": facts, "actions": queued}


def render(b: Dict[str, Any]) -> str:
    """Plain-text briefing as a person would read it."""
    titles = {"what_changed": "What changed", "why_it_matters": "Why it matters", "next": "What next"}
    lines = [f"Operations briefing for {b['day']}  [{b['status']}]"]
    for s in SECTIONS:
        if b["published"][s]:
            lines.append(f"{titles[s]}:")
            lines += [f"  - {x}" for x in b["published"][s]]
    if b["rejected"]:
        lines.append(f"Withheld for review ({len(b['rejected'])} sentence(s) failed verification).")
    return "\n".join(lines)
