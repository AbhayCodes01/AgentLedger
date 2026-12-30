"""Eligibility engine. All policy maths lives here, never in the LLM.
Each decision carries (document section) citations that must match /policies."""
from datetime import date
from .db import TODAY

ADDENDUM_DATE = date(2026, 12, 1)
REVIEW_LIMIT_PAISE = 25_000_00

def check(con, order_id):
    o = con.execute("""SELECT o.*, a.tier, s.status FROM orders o JOIN accounts a ON a.id=o.account_id
                       JOIN shipments s ON s.order_id=o.id WHERE o.id=?""", (order_id,)).fetchone()
    def out(decision, reason, cites, fee=0):
        refund = o["amount_paise"] - fee if decision == "eligible" else 0
        return {"order_id": order_id, "decision": decision, "reason": reason, "citations": cites,
                "fee_paise": fee, "refund_paise": refund}
    if o is None:
        return {"order_id": order_id, "decision": "not_found", "refund_paise": 0}
    if con.execute("SELECT 1 FROM refunds WHERE order_id=?", (order_id,)).fetchone():
        return out("denied", "already refunded", ["Refund Policy §5"])
    if o["amount_paise"] > REVIEW_LIMIT_PAISE:
        return out("escalate", "high value, needs manual review", ["Fraud Escalation §1"])
    if o["delivered_on"] is None:
        return out("eligible", "not delivered, full refund on cancellation", ["Shipping and SLA §3"])
    delivered = date.fromisoformat(o["delivered_on"])
    age = (TODAY - delivered).days
    enterprise, defective = o["tier"] == "enterprise", bool(o["defective"])
    if o["category"] == "clearance" and not defective:
        return out("denied", "final sale", ["Refund Policy §4"])
    window = 45 if enterprise else 30
    if age > window:
        return out("denied", f"{age} days is past the {window}-day window",
                   ["Account Tier Rules §1" if enterprise else "Refund Policy §2"])
    if age <= 14 or defective or enterprise:
        cite = "Warranty §2" if defective else "Account Tier Rules §2" if enterprise else "Refund Policy §3"
        return out("eligible", "no restocking fee", [cite])
    newer = o["category"] == "electronics" and delivered >= ADDENDUM_DATE
    pct, cite = (15, "Addendum 2026-12 §1") if newer else (10, "Refund Policy §3")
    return out("eligible", f"{pct}% restocking fee", [cite], o["amount_paise"] * pct // 100)
