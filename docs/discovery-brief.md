# Discovery brief: a morning briefing for support operations

> **This is a fictional scenario.** The company, its teams and every ticket are invented.
> No real customer was interviewed. The constraints are plausible, not observed.

## Customer
The head of support operations at a software company with three queues (billing, technical,
onboarding), about 110 tickets a day. Every morning they need three answers before stand-up:
**What changed? Why does it matter? What should we do next?**

## What is broken
- An analyst spends the first hour of every day building charts by hand.
- A previous AI pilot pasted a week of raw tickets into a chat model and asked for "insights".
  It reported an SLA miss rate of 18% when the real figure was 6%, and blamed "the new
  release" for a spike that was actually an invoice-email bug. Nobody could tell which
  sentences were true, so the team stopped reading it.
- On days when the ticket export failed, dashboards showed "volume down 100%".

## The constraint that shapes the design
The head of support, in plain words:
1. **Every number must be traceable** to a definition and a query. "The model said so" is not a source.
2. **No claimed cause without evidence.** "Because of X" needs data that shows X.
3. A missing day of data must be reported as missing, never as zero demand.
4. Suggested actions are welcome, but **nobody gets a ticket assigned without a person agreeing**,
   and one problem must not create a new ticket every day it continues.

## What success looks like
- The briefing is ready before stand-up and every sentence shows its sources.
- Real incidents appear on the first morning they are visible, and keep appearing while they last.
- Quiet days say "nothing unusual" in one line.

## Out of scope
Real ticketing-system connectors, per-agent performance, forecasting, alert paging, and a UI.

## Open questions I could not answer without a real customer
- What counts as "normal" for a team whose staffing changed on purpose? (The baseline treats it as an anomaly until it is reset.)
- How many false alarms a week will people tolerate before they stop reading?
- Which actions may the system propose, and to whom?
