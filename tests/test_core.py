import unittest
from app import db, rules, executor

class Core(unittest.TestCase):
    def setUp(self):
        self.con = db.connect(":memory:"); db.seed(self.con)
    def run_refund(self, oid, key, chaos=False):
        return executor.execute(self.con, oid, key, chaos, sleep=lambda s: None)
    def count(self, oid):
        return self.con.execute("SELECT COUNT(*) FROM refunds WHERE order_id=?", (oid,)).fetchone()[0]
    def test_double_click(self):
        self.assertEqual(self.run_refund("ORD-1005", "k1")["status"], "refunded")
        self.assertEqual(self.run_refund("ORD-1005", "k1")["status"], "already_done")
        self.assertEqual(self.run_refund("ORD-1005", "k2")["status"], "rejected")
        self.assertEqual(self.count("ORD-1005"), 1)
    def test_503_recovers(self):
        r = self.run_refund("ORD-1001", "a", True)
        self.assertEqual((r["status"], len(r["trace"])), ("refunded", 1))
    def test_timeout_compensates(self):
        self.assertEqual(self.run_refund("ORD-1026", "b", True)["status"], "escalated")
        s = self.con.execute("SELECT status FROM shipments WHERE order_id='ORD-1026'").fetchone()[0]
        self.assertEqual((s, self.count("ORD-1026")), ("in_transit", 0))
    def test_fee_maths(self):
        d = rules.check(self.con, "ORD-1016")  # electronics? see category; 20 days old
        self.assertEqual(d["refund_paise"] + d["fee_paise"],
                         (500 + 16*137) * 100 if d["decision"] == "eligible" else 0)

if __name__ == "__main__":
    unittest.main()
