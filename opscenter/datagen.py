"""Fictional support-desk tickets for 90 days, with planted incidents and gold labels.

    python -m opscenter.datagen      # rewrites data/ ; a test checks it never drifts

Planted:
  I1  billing volume spike, days 75-78, driven by an 'invoice-email' tag (bug in invoice emails)
  I2  technical SLA misses on weekends from day 60 (weekend staffing cut)
  I3  data gap: day 83 has no rows at all (ingest failure, NOT zero demand)
  T1  onboarding volume grows ~3% a week: a trend, not an anomaly
"""

import csv
import json
import math
import os
import random
from datetime import date, timedelta
from typing import Any, Dict, List

SEED = 909
START = date(2026, 1, 5)          # a Monday
DAYS = 90
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
TEAMS = {"billing": 40, "technical": 60, "onboarding": 20}
SLA_MIN = {"P1": 60, "P2": 240, "P3": 1440}
TAGS = {"billing": ["refund", "invoice-question", "payment-failed", "plan-change"],
        "technical": ["login", "api-error", "slow-dashboard", "export"],
        "onboarding": ["setup", "import", "training"]}


def poisson(rng: random.Random, lam: float) -> int:
    """Knuth's method (small lambda) or a normal approximation (large lambda)."""
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    l, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= l:
            return k
        k += 1


def build() -> Dict[str, Any]:
    """Generate tickets and gold labels."""
    rng = random.Random(SEED)
    rows: List[Dict[str, Any]] = []
    n = 0
    for d in range(DAYS):
        day = START + timedelta(days=d)
        if d == 83:
            continue                                            # I3: nothing ingested
        weekend = day.weekday() >= 5
        for team, base in TEAMS.items():
            lam = base * (0.45 if weekend else 1.0)
            if team == "onboarding":
                lam *= 1.03 ** (d / 7)                          # T1 trend
            if team == "billing" and 75 <= d <= 78:
                lam *= 2.6                                      # I1
            for _ in range(poisson(rng, lam)):
                n += 1
                prio = rng.choices(["P1", "P2", "P3"], [0.1, 0.5, 0.4])[0]
                target = SLA_MIN[prio]
                slow = 4.0 if (team == "technical" and weekend and d >= 60) else 1.0   # I2
                minutes = int(rng.lognormvariate(math.log(target * 0.35 * slow), 0.6))
                tag = rng.choice(TAGS[team])
                if team == "billing" and 75 <= d <= 78 and rng.random() < 0.62:
                    tag = "invoice-email"
                elif team == "billing" and rng.random() < 0.02:
                    tag = "invoice-email"
                rows.append({"ticket_id": f"T{n:06d}", "created": day.isoformat(), "team": team, "priority": prio,
                             "tag": tag, "first_response_min": minutes, "sla_target_min": target})
    gold = {
        "incidents": [
            {"id": "I1", "team": "billing", "metric": "volume", "start": (START + timedelta(days=75)).isoformat(),
             "end": (START + timedelta(days=78)).isoformat(), "driver_tag": "invoice-email"},
            {"id": "I2", "team": "technical", "metric": "sla_miss_rate", "start": (START + timedelta(days=60)).isoformat(),
             "end": (START + timedelta(days=DAYS - 1)).isoformat(), "weekends_only": True},
        ],
        "data_gaps": [(START + timedelta(days=83)).isoformat()],
        "trends_not_anomalies": [{"team": "onboarding", "metric": "volume", "weekly_growth": 0.03}],
        "start": START.isoformat(), "days": DAYS,
    }
    return {"rows": rows, "gold": gold}


def write(data: Dict[str, Any], root: str = ROOT) -> None:
    """Write tickets.csv and gold.json."""
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "tickets.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data["rows"][0]), lineterminator="\n")
        w.writeheader()
        w.writerows(data["rows"])
    with open(os.path.join(root, "gold.json"), "w") as f:
        json.dump(data["gold"], f, indent=1)


def main() -> None:
    """Regenerate data/."""
    data = build()
    write(data)
    print(f"wrote {len(data['rows'])} tickets over {DAYS} days")


if __name__ == "__main__":
    main()
