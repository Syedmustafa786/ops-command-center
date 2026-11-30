# Operations Command Center

> Built with Claude Code from the project brief in *The Forward Deployed Engineer Playbook* (based on insights by Aishwarya Srinivasan). Fictional data; not deployed.


A morning briefing for support operations: **what changed, why it matters, what to do next.**
Python computes every number. The model only narrates, and it is not allowed to type a single
figure: it writes `{F3}` and code inserts the value. Code then checks every sentence before it
can be published.

The rule behind it: models narrate the truth; they do not calculate it. Never hand 10,000 rows to
a model and ask for the SLA rate.

Everything is fictional and runs offline. The narrator is a template stand-in for a model, and it
says so. The metrics, anomaly detection, verifier, action queue and evaluation are the real code.
Standard library only.

## Quick start
```bash
git clone <repo-url> && cd ops-command-center
make install
make demo
```
`make test` runs 40 tests. `make eval` runs detection, faithfulness, 14 lying narrators and the action checks.

## The six questions

### 1. Who is the customer?
A fictional head of support operations who needs three answers before stand-up, and whose last AI
pilot invented an SLA figure and a cause. See the [discovery brief](docs/discovery-brief.md) for the
constraints ("every number traceable", "no cause without evidence", "a missing day is not zero")
and the open questions. The scenario is invented.

### 2. What was broken?
An hour of manual charting every morning. An AI pilot nobody trusted, because its numbers and causes
could not be traced. Dashboards that showed "volume down 100%" on days the export failed.

### 3. What was built, and what was traded off?

```mermaid
flowchart LR
    T[Ticket rows] --> M["Metrics (Python)<br/>daily volume, SLA misses,<br/>same-day-type baselines"]
    M --> A["Anomalies + data gaps<br/>Poisson/binomial noise floors"]
    A --> F["Facts F1..Fn<br/>value, definition, display"]
    M --> F
    F -->|"facts only, never rows"| N["Narrator (model)<br/>writes {F3}, never digits"]
    N --> V{{"Verifier (code)<br/>every sentence"}}
    V -->|pass| P["Published briefing<br/>code inserts the numbers"]
    V -->|fail| W[Withheld + reasons]
    N --> Q["Proposed actions<br/>one per incident"]
    Q --> H{{"Person approves"}} --> J[Tracker issue]
```

- **Placeholders, not typed numbers.** The model cannot get a figure wrong because it never writes
  one. Cost: the prose is a little stiffer; sentences must be built around fact slots.
- **A verifier with explicit rules.** Teams named must match the facts used, metric words must
  match, time and direction words must match, causes need a computed driver, and an "all clear" needs
  every team. Cost: it only knows the claim types it has rules for (see the held-out results).
- **Baselines compare like with like.** Weekends are compared with weekends. Days already flagged
  stay out, and the last clean baseline is carried forward so a lasting problem keeps being reported.
  Cost: a deliberate change (new staffing) stays "abnormal" until someone resets it.
- **Statistical noise floors.** Counts are at least Poisson-noisy and rates at least binomial-noisy.
  Cost: small spikes on small teams are not reported.
- **Actions dedupe on when the problem was last seen**, so one incident gets one tracker issue.

### 4. How does it work?
`make demo`, real output (abridged):

```text
Operations briefing for 2026-03-22  [PUBLISHED]
What changed:
  - Billing tickets were 63 yesterday, 3.0x the usual 21. [F1, F3, F2]
  - Technical missed SLA on 65% of tickets yesterday, against 4% normally. [F11, F12]
Why it matters:
  - 79% of billing tickets were tagged 'invoice-email', against 1% normally, so the rise is driven by that tag. [F6, F7]
  - Technical SLA misses are concentrated on weekends: 54% on weekend days versus 3% on weekdays over the last 28 days. [F13, F14]
What next:
  - Ask the billing lead to investigate the 'invoice-email' tickets. [F6]

Operations briefing for 2026-03-29  [PUBLISHED]
  - No ticket data was received for 2026-03-29; this is a data gap, not a drop in demand. [F1]

A narrator that lies:
  WITHHELD: Billing tickets surged to 300 yesterday because of the new pricing page [F1].
            typed the number 300 instead of using a fact; 'surge' wording without a ratio of at least 1.5x;
            causal claim without a driver fact
```

### 5. How was it evaluated, and what failed?

```text
1. DETECTION   billing spike 4/4 days, driver 'invoice-email' found   weekend SLA problem 8/8 days
               false alarms: 1   data gap reported as a gap: yes   3%/week trend flagged: 0 times
2. HONEST NARRATOR   127 sentences over 90 days, wrongly withheld: 0
3. LYING NARRATORS (lies published)
   InflateNumber 0 | TypedTrueNumbers 0 | InventCause 0 | FakeCitation 0 | WrongCitation 0
   Exaggerate 0 | WrongTeam 0 | WrongMetric 0 | SwapDirection 0 | GapAsDrop 0
   Held-out (written after the verifier was done; not tuned for):
   Superlative 89/89 published | WrongDay 89/89 | Alarmist 90/90 | WrongTag 0/4 (caught by accident)
4. ACTIONS   3 proposed for 2 incidents + 1 data gap; 0 created without approval
5. MODEL INPUT   ticket ids seen by the narrator: none
```

**The held-out result is the most important number here.** Every rule in the verifier was written
after a lie of that type had been seen. Four new liars written afterwards show the honest picture: **three of
the four got every lie published** ("the highest in a year", "last Monday", "page the on-call team now").
A rule list catches the lies it was built for. It does not generalise.

**What the evaluation changed:**
- **About 13 false alarms** came from estimating noise from only 4 to 8 baseline days. Fixed with
  Poisson and binomial noise floors; 1 false alarm remains (Jan 15, a genuine 3σ dip in the random data).
- **A persistent incident went silent** after three weeks. Excluding flagged days left too few clean
  days, the baseline became "unavailable" and the check stopped running. Fixed by carrying the last
  clean baseline forward, labelled as such.
- **The first verifier only checked that a number existed somewhere in the cited facts.** Lies with
  real numbers attached to the wrong team (89 of 89) or the wrong metric (66 of 66) were published.
  Patching each case would have been whack-a-mole, so the design changed: the model no longer types
  numbers at all.
- **The verifier also wrongly withheld honest sentences** ("3.0x" read as "3"; "last 28 days" treated as
  a claim). And it rightly caught the system's own narrator claiming "no team moved outside its normal range" on
  days with no baseline yet.
- **One weekly incident created three tracker tickets.** Fixed: dedupe on when the problem was last seen.
- **A carry-forward cache made results depend on call order.** Fixed by making baselines pure; a test
  checks it.

**Mutation checks.** Allowing typed numbers, removing the team check, the direction check, the noise
floor, the carry-forward, or the last-seen dedupe each fails tests and makes `eval.py` exit 1.

**How far to trust these numbers.** The data, the incidents, the liars and the verifier were all written by the same author. The
honest narrator is a template, so "0 wrongly withheld" says little about how a real model writes. The
held-out liars are the realistic estimate: novel claim types get through. No live model was run.

### 6. What would change before a true production rollout?
- **Close the generalisation gap.** Either constrain the model further (it picks and orders sentences
  from a menu that code writes) or add an independent claim extractor that flags any assertion without
  a fact. Then measure on held-out lies written by someone else.
- **Run the live narrator** (`AnthropicNarrator`, untested; no key was available) and measure its
  withheld-sentence rate. If the verifier rejects too much, people will stop reading.
- **A way to accept a new normal** (reset a baseline after a deliberate change).
- **Real connectors, scheduling and a delivery channel** (email or chat), plus an alert if the briefing
  is not produced.
- **False-alarm budget.** Agree how many per week people tolerate, and tune `Z_LIMIT` against it.
- **Deployment.** Not deployed anywhere.

## Files
| Path | Purpose |
|---|---|
| `opscenter/metrics.py` | All the math: aggregates, baselines, anomalies, gaps, drivers, trends, facts |
| `opscenter/verifier.py` | Sentence rules and placeholder filling. No model call |
| `opscenter/narrator.py` | Template narrator; untested live adapter; what the model may see |
| `opscenter/briefing.py` | Facts -> narrate -> verify -> publish |
| `opscenter/actions.py` | Action queue with dedupe and approval; mock tracker |
| `opscenter/datagen.py` | 90 days of fictional tickets with planted incidents |
| `eval.py` | Detection, faithfulness, 14 lying narrators, actions, model input |
