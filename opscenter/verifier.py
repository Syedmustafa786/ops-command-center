"""Code checks every sentence before it can be published. No model call here.

The model writes placeholders ({F3}) where numbers go and code fills them in, so the model
never types a figure. A sentence passes only if:
  * it uses or cites at least one fact, and every referenced id exists;
  * it types no digits of its own, except window lengths written in a used fact's definition
    ("28 days") and ISO dates that are a used fact's date;
  * every team it names is the team of a fact it uses;
  * its metric words match the facts it uses ("volume/tickets were" vs "SLA/missed");
  * ratio words (doubled, tripled, halved) are within 15% of a used ratio fact;
  * trend words (surged, plunged, ...) use a ratio that really moved that way;
  * causal words (because, due to, driven by, ...) use a 'driver' fact;
  * an "all clear" claim uses a ratio fact for every team;
  * time words match fact kinds ("yesterday" -> a day-level fact, "usual/normally" -> a baseline,
    "weeks before" -> a trend);
  * direction words (above/below, rose/fell) agree with what the used facts show.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List

from .metrics import Fact, display

PLACEHOLDER = re.compile(r"\{(F\d+)\}")
CITE = re.compile(r"\[(F\d+)\]")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
CAUSAL = re.compile(r"\b(because|due to|caused by|driven by|as a result of|led to|owing to)\b", re.I)
RATIO_WORDS = {"doubled": 2.0, "tripled": 3.0, "halved": 0.5, "quadrupled": 4.0}
UP_WORDS = re.compile(r"\b(surged|spiked|soared|jumped|exploded)\b", re.I)
DOWN_WORDS = re.compile(r"\b(plunged|plummeted|collapsed|crashed|fell)\b", re.I)
TEAMS = ("billing", "technical", "onboarding")
SLA_WORDS = re.compile(r"\b(sla|missed|misses|first response)\b", re.I)
VOLUME_WORDS = re.compile(r"\b(volume|volumes|tickets were|demand)\b", re.I)
ALL_CLEAR = re.compile(r"\b(no team|all teams|nothing unusual|normal range)\b", re.I)
UP_DIR = re.compile(r"\b(above|higher|more than|rose|risen|increased?|exceeded|up)\b", re.I)
DOWN_DIR = re.compile(r"\b(below|lower|fewer|fell|dropped|decreased?|under|down)\b", re.I)
TIME_RULES = [
    (re.compile(r"\byesterday\b", re.I), {"volume", "rate", "ratio"}, "'yesterday' without a day-level fact"),
    (re.compile(r"\b(usual|normally)\b", re.I), {"baseline", "driver"}, "'usual/normally' without a baseline fact"),
    (re.compile(r"\b(weeks before|trending)\b", re.I), {"trend"}, "'trend' wording without a trend fact"),
]


def direction(used: List[Fact]) -> int:
    """+1 if the used facts show a rise, -1 a fall, 0 if they do not say."""
    for f in used:
        if f.kind in ("ratio", "trend") and abs(f.value - 1) > 0.05:
            return 1 if f.value > 1 else -1
    for v in used:
        if v.kind in ("volume", "rate"):
            b = next((x for x in used if x.kind == "baseline" and x.team == v.team and x.metric == v.metric), None)
            if b and b.value and abs(v.value - b.value) / b.value > 0.05:
                return 1 if v.value > b.value else -1
    return 0


@dataclass
class Check:
    """Verdict for one sentence."""
    sentence: str
    ok: bool
    problems: List[str] = field(default_factory=list)


def family(f: Fact) -> str:
    if f.metric in ("sla_miss_rate", "weekend", "weekday"):
        return "sla"
    if f.metric == "volume":
        return "volume"
    if f.metric.startswith("tag:"):
        return "tag"
    return "other"


def check_sentence(sentence: str, facts: Dict[str, Fact]) -> Check:
    """Apply every rule to one sentence (in its placeholder form)."""
    problems: List[str] = []
    ids = PLACEHOLDER.findall(sentence) + CITE.findall(sentence)
    if not ids:
        problems.append("uses no fact")
    unknown = sorted({i for i in ids if i not in facts})
    if unknown:
        problems.append(f"references unknown facts {unknown}")
    used = [facts[i] for i in dict.fromkeys(ids) if i in facts]
    body = CITE.sub(" ", PLACEHOLDER.sub(" ", sentence))

    for d in ISO_DATE.findall(body):
        if d not in {f.date for f in used}:
            problems.append(f"date {d} is not the date of a used fact")
    body_nodates = ISO_DATE.sub(" ", body)
    window_lengths = {n for f in used for n in NUMBER.findall(ISO_DATE.sub(" ", f.definition))}
    for n in NUMBER.findall(body_nodates):
        if n not in window_lengths:
            problems.append(f"typed the number {n} instead of using a fact")

    lowered = body.lower()
    teams_used = {f.team for f in used if f.team}
    for t in TEAMS:
        if re.search(rf"\b{t}\b", lowered) and t not in teams_used:
            problems.append(f"names '{t}' but uses no {t} fact")

    families = {family(f) for f in used}
    if SLA_WORDS.search(body) and not VOLUME_WORDS.search(body) and families - {"sla"}:
        problems.append("SLA wording but uses non-SLA facts")
    if VOLUME_WORDS.search(body) and not SLA_WORDS.search(body) and families - {"volume", "tag", "other"}:
        problems.append("volume wording but uses non-volume facts")

    ratios = [f.value for f in used if f.kind in ("ratio", "trend")]
    for word, factor in RATIO_WORDS.items():
        if re.search(rf"\b{word}\b", lowered) and not any(abs(r - factor) / factor <= 0.15 for r in ratios):
            problems.append(f"'{word}' is not supported by a used ratio")
    if UP_WORDS.search(body) and not any(r >= 1.5 for r in ratios):
        problems.append("'surge' wording without a ratio of at least 1.5x")
    if DOWN_WORDS.search(body) and not any(r <= 0.67 for r in ratios):
        problems.append("'fall' wording without a ratio of at most 0.67x")
    if CAUSAL.search(body) and not any(f.kind == "driver" for f in used):
        problems.append("causal claim without a driver fact")
    for rx, kinds, message in TIME_RULES:
        if rx.search(body) and not any(f.kind in kinds for f in used):
            problems.append(message)
    actual = direction(used)
    if actual and (UP_DIR.search(body) if actual < 0 else DOWN_DIR.search(body)):
        problems.append("direction words contradict the facts used")
    if ALL_CLEAR.search(body):
        covered = {f.team for f in used if f.kind == "ratio"}
        if not set(TEAMS) <= covered:
            problems.append(f"'all clear' claim without a ratio fact for {sorted(set(TEAMS) - covered)}")
    return Check(sentence, not problems, problems)


def fill(sentence: str, facts: Dict[str, Fact]) -> str:
    """Insert code-computed values for placeholders and list the sources at the end."""
    ids = list(dict.fromkeys(PLACEHOLDER.findall(sentence) + CITE.findall(sentence)))
    text = CITE.sub("", PLACEHOLDER.sub(lambda m: display(facts[m.group(1)].value, facts[m.group(1)].unit), sentence))
    text = re.sub(r"\s+([.,;])", r"\1", re.sub(r"\s{2,}", " ", text)).strip()
    return f"{text} [{', '.join(ids)}]"
