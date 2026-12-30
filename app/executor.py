"""Refund executor. Called only by the approval click, never by the LLM."""
import time
from . import rules

CHAOS_503, CHAOS_TIMEOUT = "ORD-1001", "ORD-1026"

def gateway(order_id, attempt, chaos):
    """Fake payment backend."""
    if chaos and order_id == CHAOS_503 and attempt == 1:
        raise ConnectionError("503 Service Unavailable")
    if chaos and order_id == CHAOS_TIMEOUT:
        raise TimeoutError("refund timed out")

def execute(con, order_id, key, chaos=False, sleep=time.sleep):
    prior = con.execute("SELECT * FROM refunds WHERE idempotency_key=?", (key,)).fetchone()
    if prior:
        if prior["order_id"] != order_id:
            return {"status": "rejected", "reason": "key belongs to another order"}
        return {"status": "already_done", "refund_paise": prior["amount_paise"]}
    d = rules.check(con, order_id)  # re-check at execution time
    if d["decision"] != "eligible":
        return {"status": "rejected", "reason": d.get("reason", d["decision"])}
    old = con.execute("SELECT status FROM shipments WHERE order_id=?", (order_id,)).fetchone()[0]
    def set_shipment(status):
        con.execute("UPDATE shipments SET status=? WHERE order_id=?", (status, order_id))
        con.commit()
    if old == "in_transit":
        set_shipment("cancelled")
    trace = []
    for attempt in range(1, 4):
        try:
            gateway(order_id, attempt, chaos)
            con.execute("INSERT INTO refunds(order_id,amount_paise,idempotency_key) VALUES(?,?,?)",
                        (order_id, d["refund_paise"], key))
            con.commit()
            return {"status": "refunded", "refund_paise": d["refund_paise"], "trace": trace}
        except (ConnectionError, TimeoutError) as e:
            trace.append(f"attempt {attempt}: {e}")
            if attempt < 3:
                sleep(0.5 * 2 ** (attempt - 1))
    set_shipment(old)  # compensate, then tell a human
    con.execute("INSERT INTO escalations(order_id,reason) VALUES(?,?)", (order_id, trace[-1]))
    con.commit()
    return {"status": "escalated", "trace": trace,
            "message": f"Refund failed. Shipment restored to {old}; escalated to a human."}
