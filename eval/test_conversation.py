"""Conversation tests: small talk that knows the user, follow-up questions when context is thin, and answers to them.
Facts are looked up in the database, so the tests also run on a changed DATA_DIR. Run: python eval/test_conversation.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
os.environ["LLM_CHAIN"] = ""
os.environ["LANGSMITH_TRACING"] = "false"

import app as A  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

cl = TestClient(A.app)
db = A.KBASE.db
EXEC = {"id": "ST-003", "role": "claims_executive"}
_n = [0]


def conv():
    _n[0] += 1
    return f"test-conv-{_n[0]}"


def ask(q, user, c):
    return cl.post("/ask", json={"question": q, "user": user, "conversation_id": c}, headers={"X-Trace": "1"}).json()


def customer(n_claims, open_only=False):
    st = " and c.status not in ('settled','rejected')" if open_only else ""
    cu = db.one(f"select p.customer_id from claims c join policies p using(policy_no) where 1=1 {st} group by p.customer_id "
                "having count(*) = ? order by p.customer_id limit 1", n_claims)["customer_id"]
    claims = [r["claim_no"] for r in db.all("select c.claim_no from claims c join policies p using(policy_no) where "
                                             "p.customer_id=? order by c.intimation_date desc", cu)]
    return {"id": cu, "role": "customer"}, claims


TESTS = []
test = lambda f: TESTS.append(f) or f


@test
def greeting_is_personal_and_asks_how_to_help():
    u, claims = customer(1)
    name = db.one("select full_name from customers where customer_id=?", u["id"])["full_name"].split()[0]
    r = ask("hi", u, conv())
    assert name in r["answer"] and claims[0] in r["answer"] and "?" in r["answer"] and not r["refused"], r


@test
def pronoun_without_context_uses_customers_only_claim():
    u, claims = customer(1)
    r = ask("And how much will it pay once it is approved?", u, conv())
    assert isinstance(r["value"], int) and claims[0] in r["answer"], r


@test
def several_claims_asks_which_then_answers():
    u, claims = customer(2, open_only=True)
    c = conv()
    r = ask("What is the status of my claim?", u, c)
    assert r["value"] is None and all(x in r["answer"] for x in claims), r
    r = ask("the second one", u, c)
    assert r["value"] and claims[1] in r["answer"], r


@test
def ambiguous_pay_asks_then_gives_share():
    u, claims = customer(1)
    c = conv()
    ask("tell me my claims", u, c)
    r = ask("then how much should I pay?", u, c)
    assert r["value"] is None and "(1)" in r["answer"] and not r["refused"], r
    r = ask("2", u, c)
    calc = A.calc_payable(A.KBASE.rules, db, claims[0]) if hasattr(A, "calc_payable") else None
    assert isinstance(r["value"], int) and r["trace"]["route"] == "compute: your share", r


@test
def staff_question_without_claim_asks_then_completes():
    c = conv()
    claim = db.one("select claim_no from claims where status='assessed' limit 1")["claim_no"]
    r = ask("who can approve it?", EXEC, c)
    assert r["value"] is None and "which claim" in r["answer"].lower(), r
    r = ask(claim, EXEC, c)
    assert r["value"] in ("Claims Executive", "Claims Manager", "Head of Claims"), r


@test
def off_topic_still_declined_mid_conversation():
    u, _ = customer(1)
    c = conv()
    ask("hi", u, c)
    r = ask("who is the prime minister of India?", u, c)
    assert r["refused"], r


@test
def noise_mid_conversation_gets_the_fixed_off_topic_reply():
    # A microphone picking up "la la" after a claim question is not a follow-up.
    u, _ = customer(1)
    c = conv()
    ask("What is the status of my claim?", u, c)
    r = ask("La La, La La la.", u, c)
    assert r["refused"] and "claims-desk assistant" in r["answer"], r
    r = ask("Haan ho gaya bol bhaai.", u, c)  # Hinglish chit-chat, no question about the claim
    assert r["refused"] and "claims-desk assistant" in r["answer"], r
    r = ask("Mera paisa kab aayega?", u, c)   # a real Hinglish follow-up still counts
    assert not r["refused"], r


@test
def changing_topic_drops_the_pending_question():
    u, _ = customer(2, open_only=True)
    c = conv()
    ask("What is the status of my claim?", u, c)
    r = ask("Is garage G-114 cashless today?", u, c)
    assert r["value"] in ("yes", "no"), r


if __name__ == "__main__":
    bad = 0
    for t in TESTS:
        try:
            t(); print("PASS ", t.__name__)
        except AssertionError as e:
            bad += 1; print("FAIL ", t.__name__, str(e)[:300])
    print(f"\n{len(TESTS) - bad} of {len(TESTS)} conversation tests passed")
    sys.exit(1 if bad else 0)
