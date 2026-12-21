"""Financial data stays out of chat and memory. Handoffs wait for confirmation."""

from fastapi.testclient import TestClient

from app.main import create_app
from app.models import ChatMessage
from app.services.llm_client import LlmTurn, ScriptedLlm
from app.services.memory_service import MemoryService
from app.settings import Settings
from tests.conftest import NOW
from tests.test_spec6_plans import _customer
from tests.test_spec8_chat import _chat, _device, _named


def test_chat_refuses_a_brokerage_question_and_does_not_call_the_model(db, tmp_path):
    identity, _accounts, phone = _customer(db, email="finance@example.com")
    _named(db, identity, phone)
    llm = ScriptedLlm([LlmTurn(content="Your balance is 10.")])
    chat = _chat(db, identity, llm, tmp_path)
    result = chat.reply(
        db,
        user_id=phone["user_id"],
        token=phone["token"],
        device=_device(db, phone),
        text="What is my brokerage account balance?",
        channel="user_text",
        now=NOW,
        model=None,
        target_device_id=None,
    )
    assert "financial accounts" in result["reply"]
    assert llm.calls == []
    stored = db.query(ChatMessage).filter(ChatMessage.user_id == phone["user_id"], ChatMessage.role == "user").one()
    assert stored.content == "[financial request withheld]"


def test_chat_refuses_a_bank_balance_question_and_does_not_call_the_model(db, tmp_path):
    identity, _accounts, phone = _customer(db, email="balance@example.com")
    _named(db, identity, phone)
    llm = ScriptedLlm([LlmTurn(content="Your balance is 10.")])
    chat = _chat(db, identity, llm, tmp_path)
    result = chat.reply(
        db,
        user_id=phone["user_id"],
        token=phone["token"],
        device=_device(db, phone),
        text="What is my bank balance?",
        channel="user_text",
        now=NOW,
        model=None,
        target_device_id=None,
    )
    assert "financial accounts" in result["reply"]
    assert llm.calls == []
    stored = db.query(ChatMessage).filter(ChatMessage.user_id == phone["user_id"], ChatMessage.role == "user").one()
    assert stored.content == "[financial request withheld]"


def test_balance_card_and_salary_phrases_are_financial():
    from app.services.fraud import FINANCIAL_REFUSAL, financial_refusal

    for text in (
        "What is my bank balance?",
        "What is my card balance?",
        "What is my checking balance?",
        "What is the balance on my debit card?",
        "What is my salary?",
        "Show my paycheck",
        "Show my paycheque",
        "What are my wages?",
        "What is my payroll?",
        "Show my direct deposit",
        "Read my bank statement",
        "What is my credit limit?",
    ):
        assert financial_refusal(text) == FINANCIAL_REFUSAL
    assert financial_refusal("what is my account") is None
    assert financial_refusal("sign in to my JERRY account") is None


def test_sign_in_to_the_jerry_account_is_not_a_financial_request(db, tmp_path):
    identity, _accounts, phone = _customer(db, email="account@example.com")
    _named(db, identity, phone)
    llm = ScriptedLlm([])
    chat = _chat(db, identity, llm, tmp_path)
    result = chat.reply(
        db,
        user_id=phone["user_id"],
        token=phone["token"],
        device=_device(db, phone),
        text="Sign in to my JERRY account",
        channel="user_text",
        now=NOW,
        model=None,
        target_device_id=None,
    )
    assert "financial accounts" not in result["reply"]
    stored = db.query(ChatMessage).filter(ChatMessage.user_id == phone["user_id"], ChatMessage.role == "user").one()
    assert stored.content == "Sign in to my JERRY account"


def test_learning_skips_bank_text_and_keeps_work_and_health(world):
    memory = MemoryService(world.svc)
    skipped = memory.learn_text(
        world.db,
        user_id=world.seed.user_id,
        text="Check my bank account.",
        channel="user_text",
        now=world.now,
    )
    assert skipped == []
    work = memory.learn_text(
        world.db,
        user_id=world.seed.user_id,
        text="I start work at 9.",
        channel="user_text",
        now=world.now,
    )
    assert any("Work is around 09:00" in row["content"] for row in work)
    habit = memory.learn_text(
        world.db,
        user_id=world.seed.user_id,
        text="I drink water.",
        channel="user_text",
        now=world.now,
    )
    assert any("Health habit: drink water" in row["content"] for row in habit)


def test_handoff_stays_unconfirmed_until_the_owner_agrees_and_is_never_delegated(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'handoff.db'}"))
    with TestClient(app) as client:
        phone = client.post(
            "/v1/auth/register",
            json={
                "email": "handoff@example.com",
                "password": "correct-horse",
                "device_name": "Phone",
                "platform": "android",
            },
        ).json()
        headers = {"Authorization": f"Bearer {phone['token']}"}
        pending = client.post(
            "/v1/tasks/handoff",
            headers=headers,
            json={"kind": "food", "utterance": "Order pasta from the corner restaurant", "confirmed": False},
        )
        assert pending.status_code == 200
        assert pending.json()["status"] == "pending_confirmation"
        assert pending.json()["delegated"] is False
        assert pending.json()["confirmed"] is False
        confirmed = client.post(
            "/v1/tasks/handoff",
            headers=headers,
            json={"kind": "food", "utterance": "Order pasta from the corner restaurant", "confirmed": True},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["status"] == "accepted"
        assert confirmed.json()["delegated"] is False
        assert "Nothing was ordered" in confirmed.json()["message"]
        money = client.post(
            "/v1/tasks/handoff",
            headers=headers,
            json={"kind": "generic", "utterance": "Pay my credit card", "confirmed": True},
        )
        assert money.status_code == 400
        assert "financial accounts" in money.json()["message"]
        listed = client.get("/v1/tasks/handoff", headers=headers)
        assert listed.status_code == 200
        assert all(row["delegated"] is False for row in listed.json()["tasks"])
