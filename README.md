# OpsLedger

A multi-turn support agent that answers from policy with citations, proposes refunds, and never refunds the same order twice.

**Live app:** https://agentledger-ydk3.onrender.com
(free hosting sleeps when idle, so the first load can be slow)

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

## Evals were run on gpt-oss-120b. Later reruns hit Groq's rate limit (HTTP 429). The live app uses gpt-oss-20b and has only been spot-checked. It once described a refund as approved before the click, so I tightened the prompt.

## Known limitations
- Data is in memory and resets on restart. There is no user login.
- The payment backend is simulated. A real timeout may mean the money moved, so its status must be checked before compensating.
- Abstention is detected by matching phrases, and citations are enforced only by the prompt.
- No seeded order exceeds INR 25,000, so the manual-review rule is not exercised by the demo.

## Post-mortem
TODO (writte by me)

## Post-Mortem: Failures and Fixes

### 1. Escalation was not recorded for unanswered questions

**What went wrong?**

When users asked questions that were not covered in the policy documents, the agent sometimes said it would escalate the question, but no record was saved in the database.

**Why did it happen?**

The code only recorded an escalation when the policy search returned no results. Sometimes the search returned documents, but those documents did not contain the actual answer.

**How did I fix it?**

I updated `app/main.py` to check the agent's final response as well. If the agent says it does not know the answer or needs to escalate, the system now saves an escalation record in the database.

**What can still go wrong?**

The system currently checks for specific words and phrases. If the agent uses different words to express that it does not know, the escalation might be missed. A better solution would be to use a separate structured flag for escalation.

### 2. Missing citations in policy answers

**What went wrong?**

When asked whether an Enterprise customer could return an item after 40 days, the agent correctly mentioned the 45-day return period but did not always provide citations for every policy rule it mentioned.

**Why did it happen?**

The original instructions did not clearly tell the agent to provide a citation for every rule, including older rules that had been replaced by newer policies.

**How did I fix it?**

I updated the system prompt in `app/agent.py` to require citations for every sentence containing a policy rule or number. I also instructed the agent to cite both policies when explaining which rule overrides the other.

**What can still go wrong?**

The agent may still generate an incorrect citation even when instructed to cite its sources. In the future, I would add a code-level check to verify that every citation matches the actual retrieved policy documents.
