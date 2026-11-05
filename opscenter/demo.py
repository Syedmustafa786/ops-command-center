"""Scripted walkthrough: an incident morning, a data-gap morning, a quiet morning, a lying narrator."""

from datetime import date, timedelta

from .briefing import CommandCenter, render
from .datagen import START
from .narrator import MockNarrator


class _Liar(MockNarrator):
    def narrate(self, facts):
        d = super().narrate(facts)
        v = next(f for f in facts if f.kind == "volume")
        d["sections"]["what_changed"].append(f"Billing tickets surged to 300 yesterday because of the new pricing page [{v.id}].")
        d["sections"]["what_changed"].append(f"Technical tickets were {{{v.id}}} yesterday.")
        return d


def main() -> None:
    """Run the demo."""
    print("Mode: template narrator in place of a model (no API key needed). All data is fictional.\n")
    cc = CommandCenter()
    for k in range(70, 83):                               # the days before, so actions dedupe naturally
        cc.brief(START + timedelta(k))
    for d, label in ((date(2026, 3, 22), "incident morning"), (date(2026, 3, 29), "data-gap morning"),
                     (date(2026, 2, 10), "quiet morning")):
        print(f"== {label} ==")
        print(render(cc.brief(d)), "\n")

    print("== A narrator that lies ==")
    b = CommandCenter(narrator=_Liar()).brief(date(2026, 3, 22))
    for r in b["rejected"]:
        print(f"  WITHHELD: {r['sentence']}\n            {'; '.join(r['problems'])}")

    print("\n== Actions wait for a person ==")
    for a in cc.actions.pending():
        print(f"  #{a['id']} {a['title']}  (from {a['anomaly_id']})")
    first = cc.actions.pending()[0]
    print(f"  approve #{first['id']} -> tracker issue {cc.actions.approve(first['id'], 'support-manager')}")
    print(f"  tracker now holds: {cc.actions.tracker()}")


if __name__ == "__main__":
    main()
