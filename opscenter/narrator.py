"""The model's job: turn facts into a short briefing (what changed / why it matters / what next)
and propose actions. It receives FACTS ONLY, never ticket rows.

It never types a number. Where a number belongs it writes a placeholder such as {F3}; code
inserts the fact's value. [F3] cites a fact without inserting it.

MockNarrator writes from templates and is honest by construction; it stands in for a model.
AnthropicNarrator is the live adapter and is untested here (no key, no network).
"""

import json
import os
from collections import defaultdict
from typing import Any, Dict, List, Protocol

from .metrics import Fact

SECTIONS = ("what_changed", "why_it_matters", "next")


class Narrator(Protocol):
    """Anything that turns facts into {"sections": {...}, "actions": [...]}."""

    def narrate(self, facts: List[Fact]) -> Dict[str, Any]:
        """Return the briefing draft."""


def facts_payload(facts: List[Fact]) -> List[Dict[str, Any]]:
    """Exactly what a model is allowed to see: ids, definitions and the permitted renderings."""
    return [{"id": f.id, "kind": f.kind, "team": f.team, "metric": f.metric, "date": f.date,
             "value_as_shown": f.renderings[0] if f.renderings else None, "definition": f.definition,
             "anomaly_id": f.anomaly_id} for f in facts]


class MockNarrator:
    """Template narrator. Uses only the permitted renderings, always cites."""

    def narrate(self, facts: List[Fact]) -> Dict[str, Any]:
        out: Dict[str, List[str]] = {s: [] for s in SECTIONS}
        actions: List[Dict[str, Any]] = []
        gap = next((f for f in facts if f.kind == "gap"), None)
        if gap:
            out["what_changed"].append(f"No ticket data was received for {gap.date}; this is a data gap, not a drop in demand [{gap.id}].")
            out["why_it_matters"].append(f"Every figure for that day is missing until the data is reloaded [{gap.id}].")
            out["next"].append(f"Ask the data team to re-run the ingest for {gap.date} [{gap.id}].")
            return {"sections": out, "actions": [{"anomaly_id": f"ingest.gap.{gap.date}", "team": "data",
                                                  "title": f"Re-run ticket ingest for {gap.date}", "cites": [gap.id]}]}
        by_anomaly: Dict[str, List[Fact]] = defaultdict(list)
        for f in facts:
            if f.anomaly_id:
                by_anomaly[f.anomaly_id].append(f)
        for aid, fs in by_anomaly.items():
            team, metric, _ = aid.split(".", 2)
            pick = lambda kind, m=None: next((f for f in fs if f.kind == kind and (m is None or f.metric == m)), None)  # noqa: E731
            drivers = [f for f in fs if f.kind == "driver"]
            if metric == "volume":
                v, b, r = pick("volume"), pick("baseline", "volume"), pick("ratio")
                out["what_changed"].append(f"{team.capitalize()} tickets were {{{v.id}}} yesterday, "
                                           f"{{{r.id}}} the usual {{{b.id}}}.")
                if len(drivers) == 2:
                    tag = drivers[0].metric.split(":", 1)[1]
                    out["why_it_matters"].append(f"{{{drivers[0].id}}} of {team} tickets were tagged '{tag}', against "
                                                 f"{{{drivers[1].id}}} normally, so the rise is driven by that tag.")
                    out["next"].append(f"Ask the {team} lead to investigate the '{tag}' tickets [{drivers[0].id}].")
                    actions.append({"anomaly_id": aid, "team": team, "title": f"Investigate spike in '{tag}' {team} tickets",
                                    "cites": [drivers[0].id, r.id]})
            else:
                v, b = pick("rate"), pick("baseline", "sla_miss_rate")
                out["what_changed"].append(f"{team.capitalize()} missed SLA on {{{v.id}}} of tickets yesterday, "
                                           f"against {{{b.id}}} normally.")
                if len(drivers) == 2:
                    out["why_it_matters"].append(f"{team.capitalize()} SLA misses are concentrated on weekends: {{{drivers[0].id}}} on weekend days "
                                                 f"versus {{{drivers[1].id}}} on weekdays over the last 28 days.")
                    out["next"].append(f"Review {team} weekend staffing with the support manager [{drivers[0].id}].")
                    actions.append({"anomaly_id": aid, "team": team, "title": f"Review {team} weekend staffing",
                                    "cites": [drivers[0].id, v.id]})
        if not by_anomaly:
            ratios = [f for f in facts if f.kind == "ratio"]
            if ratios:
                out["what_changed"].append("No team moved outside its normal range yesterday " + "".join(f"[{f.id}]" for f in ratios) + ".")
            else:                                         # no baseline yet: "normal" is unknown, say so
                vols = [f for f in facts if f.kind == "volume"]
                out["what_changed"].append("There is not enough history yet to say what is normal; ticket volumes were "
                                           + ", ".join(f"{f.team} {{{f.id}}}" for f in vols) + ".")
        for t in (f for f in facts if f.kind == "trend" and f.value >= 1.15):
            out["why_it_matters"].append(f"{t.team.capitalize()} volume is trending up: the last 4 weeks were "
                                         f"{{{t.id}}} the 4 weeks before.")
        return {"sections": out, "actions": actions}


class AnthropicNarrator:
    """Live adapter. UNTESTED here (no key). Sends facts only."""

    def __init__(self, model: str = "") -> None:
        import anthropic

        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self.client = anthropic.Anthropic(api_key=key)
        self.model = model or os.environ.get("OPS_MODEL", "claude-sonnet-5-5")

    def narrate(self, facts: List[Fact]) -> Dict[str, Any]:
        prompt = (
            "Write a morning operations briefing from these FACTS ONLY. Sections: what_changed, why_it_matters, next. "
            "NEVER type a number. Where a number belongs, write the fact id in braces, e.g. {F3}; code inserts the value. "
            "Cite facts you mention without a number as [F3]. Name the team of every fact you use. Do not claim causes "
            "unless you use a fact of kind 'driver'. Also propose actions for anomalies. Reply with JSON only: "
            '{"sections": {"what_changed": [..], "why_it_matters": [..], "next": [..]}, '
            '"actions": [{"anomaly_id": "..", "team": "..", "title": "..", "cites": ["F1"]}]}\n'
            f"FACTS: {json.dumps(facts_payload(facts))}"
        )
        reply = self.client.messages.create(model=self.model, max_tokens=1500, messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in reply.content if getattr(b, "type", "") == "text")
        return json.loads(text[text.find("{"): text.rfind("}") + 1])
