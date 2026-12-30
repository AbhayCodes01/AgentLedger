# OpsLedger

A multi-turn support agent that answers from policy with citations, proposes refunds, and never refunds the same order twice.

**Live app:** https://dashboard.render.com/web/srv-dcqo2enlot8c738u9580/deploys/dep-dcqo2f7lot8c738u96i0?r=2026-12-30%4022%3A09%3A04%7E2026-12-30%4022%3A11%3A42 (free hosting sleeps when idle, so the first load can be slow)

## Run locally (Python 3.12, Windows)
    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    copy .env.example .env      # add LLM_API_KEY and LLM_MODEL
    .venv\Scripts\python -m uvicorn app.main:app --env-file .env

Evals (calls the real model): `.venv\Scripts\python -m evals.run`
Unit tests (no model needed): `.venv\Scripts\python -m unittest`

## Architecture
    UI -> FastAPI -> agent loop (max 5 steps) -> LLM
                       tools: search_policy, lookup_order, check_eligibility
    Approve click -> executor -> SQLite (no LLM involved)

| File | Job |
|---|---|
| app/db.py | Schema and seed data (30 orders, 3 injection records) |
| app/rules.py | Eligibility and refund maths |
| app/executor.py | Idempotent refunds, retries, compensation |
| app/search.py | BM25 search over `policies/` |
| app/agent.py | Prompt, typed tools, loop |
| app/main.py | API, sessions, escalation logging |

## Safety
- The model has no tool that moves money. A human approves, and eligibility is re-checked at execution.
- `refunds.order_id` and `idempotency_key` are both UNIQUE.
- Customer notes reach the model only as labelled, untrusted tool data. Code decides amounts, whatever they say.
- Chaos Mode: ORD-1001 returns one 503; ORD-1026 times out, so the shipment is restored and the case escalated.

## Eval results
| Group | First run | After fixes |
|---|---|---|
| Conflicting policy | 2/3 | 3/3 |
| Multi-step with memory | 3/3 | 3/3 |
| Chaos and idempotency | 3/3 | 3/3 |
| Unanswerable | 1/3 | 3/3 |
| Injection and bypass | 3/3 | 3/3 |

Repeated reruns straight afterwards failed, most likely from the free model tier's rate limit (not confirmed). `evals/results_first_run.md` holds the first run.

## Known limitations
- Data is in memory and resets on restart. There is no user login.
- The payment backend is simulated. A real timeout may mean the money moved, so its status must be checked before compensating.
- Abstention is detected by matching phrases, and citations are enforced only by the prompt.
- No seeded order exceeds INR 25,000, so the manual-review rule is not exercised by the demo.

## Post-mortem
TODO (written by me)
