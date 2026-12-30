import re, threading, uuid
from pathlib import Path
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from . import agent, db, executor

app = FastAPI(title="OpsLedger")
con = db.connect(":memory:")  # demo data resets on restart
db.seed(con)
lock = threading.Lock()
ABSTAIN = re.compile(r"i don't know|i do not know|i don't have|escalating (this|your)", re.I)
sessions = {}

class ChatIn(BaseModel):
    message: str
    session_id: str = ""

class ApproveIn(BaseModel):
    session_id: str
    proposal_id: str
    chaos: bool = False

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent.parent / "static" / "index.html")

@app.post("/chat")
def chat(body: ChatIn):
    sid = body.session_id or str(uuid.uuid4())
    with lock:
        session = sessions.setdefault(sid, {"history": [], "proposals": {}})
        size = len(session["history"])
        try:
            out = agent.chat(con, session, body.message)
        except (httpx.HTTPError, KeyError) as e:
            del session["history"][size:]
            raise HTTPException(502, f"LLM unavailable: {type(e).__name__}")
    # code, not the model, records an unanswerable question
        empty = any(t["tool"] == "search_policy" and isinstance(t["result"], dict) for t in out["trace"])
        if empty or ABSTAIN.search(out["reply"].replace("\u2019", "'")):
            con.execute("INSERT INTO escalations(order_id,reason) VALUES(?,?)", ("-", "no policy: " + body.message[:200]))
            con.commit()
    return {"session_id": sid, **out}

@app.post("/approve")
def approve(body: ApproveIn):
    with lock:
        oid = sessions.get(body.session_id, {}).get("proposals", {}).get(body.proposal_id)
        if not oid:
            raise HTTPException(404, "unknown proposal")
        return executor.execute(con, oid, body.proposal_id, body.chaos)

@app.get("/state")
def state():
    with lock:
        return {t: [dict(r) for r in con.execute(q)] for t, q in {
            "orders": "SELECT o.id, o.category, o.amount_paise, s.status FROM orders o JOIN shipments s ON s.order_id=o.id",
            "refunds": "SELECT * FROM refunds", "escalations": "SELECT * FROM escalations"}.items()}
