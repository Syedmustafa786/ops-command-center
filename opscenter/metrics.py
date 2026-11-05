"""All the math. Python computes every number; the model only gets to repeat them.

Each number a briefing may use becomes a Fact with an id, a definition and the exact
renderings a sentence may use for it (e.g. 0.4123 -> "41", "41.2").
"""

import csv
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Set, Tuple

BASELINE_DAYS = 28
MIN_BASELINE_POINTS = 4
Z_LIMIT = 3.0
MIN_VOLUME_FOR_RATE = 10
DRIVER_MIN_SHIFT = 0.20          # a tag must gain 20 share points to count as a driver


@dataclass
class Fact:
    """One computed number the narrator may cite."""
    id: str
    kind: str                      # volume | baseline | ratio | rate | driver | gap | trend | z
    team: Optional[str]
    metric: str
    date: str
    value: float
    unit: str                      # tickets | x | rate | date | z
    definition: str
    renderings: Tuple[str, ...] = ()
    anomaly_id: Optional[str] = None


@dataclass
class Day:
    """Aggregates for one team on one day."""
    volume: int = 0
    misses: int = 0
    tags: Counter = field(default_factory=Counter)

    @property
    def miss_rate(self) -> float:
        return self.misses / self.volume if self.volume else 0.0


def display(value: float, unit: str) -> str:
    """The one string code inserts for a {F#} placeholder."""
    if unit == "tickets":
        return f"{value:.0f}"
    if unit == "x":
        return f"{value:.1f}x"
    if unit == "rate":
        return f"{value * 100:.0f}%"
    if unit == "z":
        return f"{value:.1f}"
    return ""


def render(value: float, unit: str) -> Tuple[str, ...]:
    """Every acceptable way to write this number in a sentence."""
    if unit == "tickets":
        return tuple(dict.fromkeys([f"{value:.0f}", f"{value:.1f}"]))
    if unit == "x":
        return tuple(dict.fromkeys([f"{value:.1f}", f"{value:.2f}"]))
    if unit == "rate":
        return tuple(dict.fromkeys([f"{value * 100:.0f}", f"{value * 100:.1f}"]))
    if unit == "z":
        return (f"{value:.1f}",)
    return ()


def load(path: str) -> Dict[date, Dict[str, Day]]:
    """Aggregate tickets.csv into day -> team -> Day. Days with no rows simply do not appear."""
    days: Dict[date, Dict[str, Day]] = defaultdict(lambda: defaultdict(Day))
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            d = days[date.fromisoformat(r["created"])][r["team"]]
            d.volume += 1
            d.misses += int(r["first_response_min"]) > int(r["sla_target_min"])
            d.tags[r["tag"]] += 1
    return days


class Metrics:
    """Computes baselines, anomalies, data gaps and the facts for a given report date."""

    def __init__(self, days: Dict[date, Dict[str, Day]], teams: Tuple[str, ...], start: date, end: date) -> None:
        self.days, self.teams, self.start, self.end = days, teams, start, end
        self.gaps: Set[date] = {start + timedelta(n) for n in range((end - start).days + 1)
                                if start + timedelta(n) not in days}
        self.flagged: Dict[Tuple[str, str], Set[date]] = defaultdict(set)
        # last clean baseline per (team, metric, weekend?): used when exclusions leave too few points,
        # so a PERSISTENT problem keeps being reported instead of silently dropping out
        self._good: Dict[Tuple[str, str, bool], List[Tuple[date, float, float]]] = defaultdict(list)
        self.anomalies: List[Dict] = []
        d = start
        while d <= end:                       # in date order, so flagged days stay out of later baselines
            if d not in self.gaps:
                for team in teams:
                    for metric in ("volume", "sla_miss_rate"):
                        a = self._check(team, metric, d)
                        if a:
                            self.anomalies.append(a)
                            self.flagged[(team, metric)].add(d)
            d += timedelta(1)

    @staticmethod
    def _same_kind(a: date, b: date) -> bool:
        return (a.weekday() >= 5) == (b.weekday() >= 5)

    def value(self, team: str, metric: str, d: date) -> Optional[float]:
        day = self.days.get(d, {}).get(team)
        if d in self.gaps or day is None:
            return None
        return float(day.volume) if metric == "volume" else day.miss_rate

    def baseline_days(self, team: str, metric: str, d: date) -> List[date]:
        """Previous 28 days of the same kind (weekday/weekend), minus gaps and flagged anomalies."""
        out = []
        for k in range(1, BASELINE_DAYS + 1):
            b = d - timedelta(k)
            if b < self.start or b in self.gaps or not self._same_kind(b, d) or b in self.flagged[(team, metric)]:
                continue
            if metric == "sla_miss_rate" and (self.days[b][team].volume < MIN_VOLUME_FOR_RATE):
                continue
            out.append(b)
        return out

    def _fresh(self, team: str, metric: str, d: date) -> Optional[Tuple[float, float]]:
        vals = [self.value(team, metric, b) for b in self.baseline_days(team, metric, d)]
        vals = [v for v in vals if v is not None]
        if len(vals) < MIN_BASELINE_POINTS:
            return None
        return statistics.mean(vals), statistics.pstdev(vals)

    def _carried(self, team: str, metric: str, d: date) -> Optional[Tuple[date, float, float]]:
        earlier = [g for g in self._good[(team, metric, d.weekday() >= 5)] if g[0] < d]
        return earlier[-1] if earlier else None

    def baseline(self, team: str, metric: str, d: date) -> Optional[Tuple[float, float]]:
        """(mean, sd) from clean same-kind days, or the last clean baseline carried forward. Pure."""
        fresh = self._fresh(team, metric, d)
        if fresh:
            return fresh
        carried = self._carried(team, metric, d)
        return (carried[1], carried[2]) if carried else None

    def baseline_source(self, team: str, metric: str, d: date) -> str:
        """Words for the fact definition: computed fresh, or carried forward from a date."""
        if self._fresh(team, metric, d):
            return f"prior {BASELINE_DAYS} days, same day-type, excl. anomalies"
        carried = self._carried(team, metric, d)
        return f"carried forward from {carried[0]} (too few clean days since)" if carried else "unavailable"

    def _check(self, team: str, metric: str, d: date) -> Optional[Dict]:
        fresh = self._fresh(team, metric, d)
        if fresh:
            self._good[(team, metric, d.weekday() >= 5)].append((d, *fresh))
        x, base = self.value(team, metric, d), self.baseline(team, metric, d)
        if x is None or base is None:
            return None
        mean, sd = base
        # Noise floors: counts are at least Poisson-noisy, rates at least binomial-noisy at today's volume.
        if metric == "volume":
            sd = max(sd, mean ** 0.5, 1.0)
        else:
            n = self.days[d][team].volume
            p = min(max(mean, 0.01), 0.99)
            sd = max(sd, (p * (1 - p) / max(n, 1)) ** 0.5)
        z = (x - mean) / sd
        if abs(z) < Z_LIMIT:
            return None
        if metric == "volume" and 0.67 < (x / mean if mean else 0) < 1.5:
            return None
        if metric == "sla_miss_rate" and (self.days[d][team].volume < MIN_VOLUME_FOR_RATE or abs(x - mean) < 0.05):
            return None
        return {"id": f"{team}.{metric}.{d.isoformat()}", "team": team, "metric": metric, "date": d.isoformat(),
                "value": x, "baseline": mean, "z": z}

    # ------------------------------------------------------------------ facts
    def facts_for(self, d: date) -> List[Fact]:
        """Every fact a briefing about day d may cite."""
        facts: List[Fact] = []

        def add(kind, team, metric, value, unit, definition, anomaly_id=None, when=d.isoformat()):
            facts.append(Fact(f"F{len(facts) + 1}", kind, team, metric, when, value, unit, definition,
                              render(value, unit), anomaly_id))
            return facts[-1]

        if d in self.gaps:
            add("gap", None, "ingest", 0, "date", f"No ticket rows at all were ingested for {d.isoformat()} "
                "(every team at zero means the pipeline failed, not that demand stopped).")
            return facts
        todays = {a["id"]: a for a in self.anomalies if a["date"] == d.isoformat()}
        for team in self.teams:
            day = self.days[d][team]
            vol_anom = todays.get(f"{team}.volume.{d.isoformat()}")
            rate_anom = todays.get(f"{team}.sla_miss_rate.{d.isoformat()}")
            add("volume", team, "volume", day.volume, "tickets", f"{team} tickets created on {d}",
                vol_anom["id"] if vol_anom else None)
            b = self.baseline(team, "volume", d)
            if b:
                add("baseline", team, "volume", b[0], "tickets", f"mean daily {team} tickets, {self.baseline_source(team, 'volume', d)}",
                    vol_anom["id"] if vol_anom else None)
                add("ratio", team, "volume", day.volume / b[0], "x", f"{team} tickets on {d} divided by that baseline",
                    vol_anom["id"] if vol_anom else None)
            add("rate", team, "sla_miss_rate", day.miss_rate, "rate", f"share of {team} tickets on {d} whose first response missed SLA",
                rate_anom["id"] if rate_anom else None)
            rb = self.baseline(team, "sla_miss_rate", d)
            if rb:
                add("baseline", team, "sla_miss_rate", rb[0], "rate", f"mean {team} SLA miss rate, {self.baseline_source(team, 'sla_miss_rate', d)}",
                    rate_anom["id"] if rate_anom else None)
            if vol_anom:
                self._volume_driver(add, team, d, vol_anom["id"])
            if rate_anom:
                self._rate_driver(add, team, d, rate_anom["id"])
        for team in self.teams:
            g = self.weekly_growth(team, d)
            if g is not None:
                add("trend", team, "volume", g, "x", f"{team} tickets in the 4 weeks to {d} divided by the 4 weeks before")
        return facts

    def _volume_driver(self, add, team: str, d: date, anomaly_id: str) -> None:
        today = self.days[d][team]
        base_days = self.baseline_days(team, "volume", d)
        base_tags: Counter = sum((self.days[b][team].tags for b in base_days), Counter())
        base_total = sum(base_tags.values()) or 1
        best = max(today.tags, key=lambda t: today.tags[t] / today.volume - base_tags[t] / base_total)
        shift = today.tags[best] / today.volume - base_tags[best] / base_total
        if shift >= DRIVER_MIN_SHIFT:
            add("driver", team, f"tag:{best}", today.tags[best] / today.volume, "rate",
                f"share of {team} tickets on {d} tagged '{best}'", anomaly_id)
            add("driver", team, f"tag:{best}", base_tags[best] / base_total, "rate",
                f"share of {team} tickets tagged '{best}' over the baseline days", anomaly_id)

    def _rate_driver(self, add, team: str, d: date, anomaly_id: str) -> None:
        window = [d - timedelta(k) for k in range(0, BASELINE_DAYS) if d - timedelta(k) >= self.start and d - timedelta(k) not in self.gaps]
        def rate(days):
            v = sum(self.days[x][team].volume for x in days)
            return sum(self.days[x][team].misses for x in days) / v if v else 0.0
        wk_end = [x for x in window if x.weekday() >= 5]
        wk_day = [x for x in window if x.weekday() < 5]
        if wk_end and wk_day and rate(wk_end) - rate(wk_day) >= DRIVER_MIN_SHIFT:
            add("driver", team, "weekend", rate(wk_end), "rate", f"{team} SLA miss rate on weekend days, last {BASELINE_DAYS} days", anomaly_id)
            add("driver", team, "weekday", rate(wk_day), "rate", f"{team} SLA miss rate on weekdays, last {BASELINE_DAYS} days", anomaly_id)

    def weekly_growth(self, team: str, d: date) -> Optional[float]:
        def total(a, b):
            return sum(self.days[x][team].volume for x in (d - timedelta(k) for k in range(a, b)) if x in self.days)
        if (d - self.start).days < 56:
            return None
        prev = total(28, 56)
        return total(0, 28) / prev if prev else None
