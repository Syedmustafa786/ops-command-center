# Runbook

Standard library only; tested on Python 3.13. Ticket data is read from `data/tickets.csv`
(columns: ticket_id, created, team, priority, tag, first_response_min, sla_target_min).

## Every morning
```python
from datetime import date
from opscenter.briefing import CommandCenter, render
cc = CommandCenter()                       # pass ActionQueue("actions.db") to keep actions across runs
print(render(cc.brief(date(2026, 3, 22))))
```
Statuses:
| Status | Meaning | Action |
|---|---|---|
| PUBLISHED | Every sentence passed verification | Read it |
| PARTIAL | Some sentences failed and were withheld | Read it; the withheld sentences and reasons are in `rejected` |
| NARRATOR_FAILED | The model step errored | The facts are still in `facts`; nothing narrated was published |

## Proposed actions
```python
for a in cc.actions.pending(): print(a)
cc.actions.approve(action_id, "your-name")     # creates the tracker issue, exactly once
cc.actions.reject(action_id, "your-name")
```
A problem that recurs within 7 days of when it was last seen does not create another action.

## When something looks wrong
| Symptom | Likely cause | What to do |
|---|---|---|
| "No ticket data was received for <date>" | Ingest failed for that day | Re-run the export; the briefing will recompute |
| Same anomaly reported every weekend | A real change (e.g. staffing) that the baseline treats as abnormal; the baseline is carried forward | Decide whether it is the new normal; if so, reset the baseline (not built yet) |
| Many sentences withheld | The model is writing numbers or claims the verifier cannot tie to facts | Check `rejected[*].problems`; it is usually the narrator, not the data |
| A sentence says something unsupported but was published | A claim type the verifier has no rule for (e.g. "highest in a year") | Report it; see README "known gaps" |

## Before every deploy
```bash
make test && make eval      # both must exit 0
```

## Settings (in `opscenter/metrics.py`)
`BASELINE_DAYS` (28), `Z_LIMIT` (3.0), `MIN_VOLUME_FOR_RATE` (10), `DRIVER_MIN_SHIFT` (0.20).
After changing any of them, run the eval: detection and false-alarm numbers will move.
