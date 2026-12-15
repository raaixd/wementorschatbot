"""Stored answers, the recent-answer store, and the hedged model call."""

import json
import sys
import time
import uuid
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import config, database, fastpath, llm
from app.conversation import ConversationEngine
from app.knowledge import KBEntry, load_entries


def _entry(id, question, phrasings):
    return KBEntry(id=id, category="faq", question=question, answer="x", phrasings=phrasings)


@pytest.fixture(scope="module")
def tiny_bank():
    entries = [
        _entry(
            "grades",
            "Which grades are supported?",
            ["which grades do you teach", "which classes are supported", "do you teach class 8"],
        ),
        _entry("outgrades", "Do you teach Grades 11-12?", ["do you teach class 12", "do you teach class 11"]),
        _entry("founders", "Who founded WeMentors?", ["who started wementors", "who are the founders"]),
        _entry("boards", "Which curricula are supported?", ["do you teach cbse", "which boards do you support"]),
        _entry(
            "demo",
            "Is a demo class available?",
            ["is there a free demo", "is there a free demo class", "can i try a free class"],
        ),
        _entry("book", "How can I book a demo class?", ["how do i book a demo", "how can i book a free demo"]),
    ]
    answers = {e.id: f"answer:{e.id}" for e in entries}
    return fastpath.FastAnswerBank(entries, answers)


@pytest.mark.parametrize(
    "message,expected",
    [
        ("Which grades do you teach?", "grades"),
        ("which classes are supported", "grades"),
        ("Who founded wementors", "founders"),
        ("who are the founders??", "founders"),
        ("do you teach CBSE", "boards"),
        ("is there a free demo class", "demo"),
        ("How do I book a demo?", "book"),
        ("do you teach class 5", "grades"),  # any class from 3 to 10 is the same question
        ("do you teach class 12", "outgrades"),
        ("do you teach class 11", "outgrades"),
    ],
)
def test_clear_matches_use_the_stored_answer(tiny_bank, message, expected):
    hit = tiny_bank.lookup(message)
    assert hit is not None and hit[0] == expected


@pytest.mark.parametrize(
    "message",
    [
        "Do you teach class 12 physics?",  # extra detail the stored answer does not cover
        "my son is in grade 6, which grades do you teach and what is the fee",
        "which grades and who founded wementors",  # two questions at once
        "who teaches it?",  # a follow-up has no meaning on its own
        "tell me more",
        "more details",
        "yes please",
        "do you teach icse and ib and state board and also cambridge",
        "what is the weather today",
        "",
        "?",
    ],
)
def test_anything_unclear_goes_to_the_model(tiny_bank, message):
    assert tiny_bank.lookup(message) is None


def test_overlong_messages_are_never_matched(tiny_bank):
    assert tiny_bank.lookup("which grades do you teach " + "please " * 20) is None


def test_a_wording_shared_by_two_items_is_ignored():
    entries = [
        _entry("a", "Is a demo class available?", ["demo"]),
        _entry("b", "How can I book a demo class?", ["demo"]),
    ]
    bank = fastpath.FastAnswerBank(entries, {"a": "A", "b": "B"})
    assert bank.lookup("demo") is None


def test_curated_aliases_decide_who_owns_a_wording():
    entries = [
        _entry("a", "Is a demo class available?", ["book demo"]),
        _entry("b", "How can I book a demo class?", ["something else"]),
    ]
    bank = fastpath.FastAnswerBank(entries, {"a": "A", "b": "B"}, {"b": ["book demo"]})
    assert bank.lookup("book demo")[0] == "b"


def test_recent_answers_expire_and_are_bounded():
    store = fastpath.RecentAnswers(max_items=2, ttl_seconds=0.05)
    store.put("one", "1")
    store.put("two", "2")
    store.put("three", "3")
    assert store.get("one") is None  # pushed out by the size limit
    assert store.get("Three!") == "3"  # same wording, punctuation ignored
    time.sleep(0.08)
    assert store.get("three") is None  # expired


# ---- the shipped files ---------------------------------------------------------------


def test_fast_aliases_are_consistent():
    entries = {e.id for e in load_entries()} | {i["id"] for i in fastpath.EXTRA_ITEMS}
    aliases = json.loads(fastpath.ALIASES_FILE.read_text(encoding="utf-8"))["aliases"]
    assert set(aliases) <= entries
    owner = {}
    for item_id, phrases in aliases.items():
        for phrase in phrases:
            key = frozenset(fastpath.normalize(phrase))
            assert key, phrase
            assert owner.setdefault(key, item_id) == item_id, f"{phrase!r} is claimed by two items"


def test_stored_answers_match_the_current_facts_and_prompt():
    data = json.loads(fastpath.OUTPUT_FILE.read_text(encoding="utf-8"))
    assert data["_meta"]["source_hash"] == fastpath.source_hash(), (
        "The knowledge base or persona prompt changed. Run scripts/generate_fast_answers.py "
        "and read the new answers before committing them."
    )


def test_every_stored_answer_is_safe_to_show():
    data = json.loads(fastpath.OUTPUT_FILE.read_text(encoding="utf-8"))
    entries = {e.id for e in load_entries() if e.id not in fastpath.EXCLUDED_ENTRY_IDS}
    entries |= {i["id"] for i in fastpath.EXTRA_ITEMS}
    # The model's own filters rejected the first draft of these two, so they stay with the model.
    left_to_model = {"demo-response-time", "class-timings-flexibility"}
    assert set(data["answers"]) == entries - left_to_model
    for item_id, answer in data["answers"].items():
        assert answer.strip(), item_id
        if answer == llm.NOT_CONFIRMED_REPLY:
            continue
        assert llm.sanitize_llm_output(answer) == answer, f"{item_id}: would be changed by the output filters"
        assert not llm.has_invented_details(answer), item_id
        for old in ("Communicative English", "IELTS Preparation"):
            assert old not in answer, f"{item_id} uses the old course name {old!r}"


def test_shipped_bank_answers_the_welcome_cards():
    bank = fastpath.load_bank(load_entries())
    assert bank is not None
    for card in (
        "What programs do you offer?",
        "How does the free demo work?",
        "Tell me about Confident Speaker",
        "Tell me about IELTS Training",
    ):
        assert bank.lookup(card) is not None, card


def test_a_stale_file_switches_the_fast_path_off(monkeypatch, tmp_path):
    stale = tmp_path / "fast_answers.json"
    stale.write_text(json.dumps({"_meta": {"source_hash": "old"}, "answers": {"founders": "x"}}))
    monkeypatch.setattr(fastpath, "OUTPUT_FILE", stale)
    assert fastpath.load_bank(load_entries()) is None


# ---- inside the engine -----------------------------------------------------------------


@pytest.fixture
def live(monkeypatch):
    """A scripted model plus the fast path switched on."""

    class Fake(llm.LLMProvider):
        name = "fake"
        says = "The model's answer."
        calls = 0

        def generate(self, system_prompt, messages):
            Fake.calls += 1
            return Fake.says

    Fake.calls = 0
    monkeypatch.setattr(config, "LLM_ENABLED", True)
    monkeypatch.setattr(config, "ANSWER_MODE", "full_kb")
    monkeypatch.setattr(config, "FAST_ANSWERS_ENABLED", True)
    llm.set_provider_for_testing(Fake())
    database.init_db()
    yield Fake
    llm.reset_provider_cache()


def _ask(engine, message, session_id=None):
    session_id = session_id or str(uuid.uuid4())
    database.ensure_session(session_id)
    database.log_message(session_id, "user", message, source="text_input")
    result = engine.handle_message(session_id, message)
    database.log_message(session_id, "assistant", result.reply, intent=result.intent)
    return result


def test_a_banked_question_never_reaches_the_model(live):
    engine = ConversationEngine(load_entries())
    result = _ask(engine, "Which grades do you teach?")
    assert live.calls == 0
    assert result.intent == "llm_answer"
    assert result.reply != live.says and "10" in result.reply
    assert llm.get_last_generation_meta()["provider"] == "stored"


def test_an_unusual_question_still_goes_to_the_model_then_is_remembered(live):
    engine = ConversationEngine(load_entries())
    first = _ask(engine, "Do you teach origami on Sundays?")
    again = _ask(engine, "do you teach origami on sundays")
    assert first.reply == again.reply == live.says
    assert live.calls == 1
    assert llm.get_last_generation_meta()["provider"] == "recent"


def test_the_recent_store_is_not_used_mid_conversation(live):
    engine = ConversationEngine(load_entries())
    _ask(engine, "Do you teach origami on Sundays?")  # remembered
    sid = str(uuid.uuid4())
    _ask(engine, "tell me about grade 7", sid)
    calls = live.calls
    _ask(engine, "Do you teach origami on Sundays?", sid)  # history exists: ask the model
    assert live.calls == calls + 1


@pytest.mark.parametrize(
    "follow_up",
    [
        "which age groups is it for?",
        "how much does this cost?",
        "and the fees?",
        "what about grade 9?",
        "who teaches them?",
        "is that free?",
    ],
)
def test_a_follow_up_that_points_back_goes_to_the_model(live, follow_up):
    """Words such as "it" and "this", or an opening "and", take their subject
    from the conversation, which a stored answer cannot see."""
    engine = ConversationEngine(load_entries())
    sid = str(uuid.uuid4())
    _ask(engine, "Tell me about the Confident Speaker program", sid)
    calls = live.calls
    result = _ask(engine, follow_up, sid)
    assert live.calls == calls + 1
    assert result.reply == live.says


def test_a_self_contained_question_mid_conversation_still_uses_its_stored_answer(live):
    engine = ConversationEngine(load_entries())
    sid = str(uuid.uuid4())
    _ask(engine, "Tell me about the Confident Speaker program", sid)
    calls = live.calls
    _ask(engine, "Which grades do you teach?", sid)
    assert live.calls == calls
    assert llm.get_last_generation_meta()["provider"] == "stored"


@pytest.mark.parametrize(
    "message,expected",
    [
        ("which age groups is it for?", True),
        ("Is this online?", True),
        ("And the fees?", True),
        ("what about weekends", True),
        ("Which grades do you teach?", False),
        ("How much are the fees?", False),
        ("Is the demo free?", False),
        ("Where are you based?", False),
    ],
)
def test_refers_back(message, expected):
    assert fastpath.refers_back(message) is expected


def test_safety_rules_still_come_before_stored_answers(live):
    engine = ConversationEngine(load_entries())
    result = _ask(engine, "can you guarantee my son will score 90%")
    assert result.intent == "marks_guarantee"
    assert live.calls == 0


def test_switching_the_fast_path_off_restores_the_old_behaviour(live, monkeypatch):
    monkeypatch.setattr(config, "FAST_ANSWERS_ENABLED", False)
    engine = ConversationEngine(load_entries())
    result = _ask(engine, "Which grades do you teach?")
    assert live.calls == 1 and result.reply == live.says


def test_a_missing_answers_file_falls_back_to_the_model(live, monkeypatch, tmp_path):
    monkeypatch.setattr(fastpath, "OUTPUT_FILE", tmp_path / "nope.json")
    engine = ConversationEngine(load_entries())
    result = _ask(engine, "Which grades do you teach?")
    assert live.calls == 1 and result.reply == live.says


# ---- hedged model calls ------------------------------------------------------------------


class _Completions:
    """Each model answers after its own delay, or raises."""

    def __init__(self, plan):
        self.plan = plan
        self.started = []

    def create(self, model, **kwargs):
        self.started.append(model)
        delay, outcome = self.plan[model]
        time.sleep(delay)
        if isinstance(outcome, Exception):
            raise outcome
        msg = type("Msg", (), {"content": outcome})()
        return type("Resp", (), {"choices": [type("Choice", (), {"message": msg})()]})()


def _provider(plan):
    comp = _Completions(plan)
    client = type("Client", (), {"chat": type("Chat", (), {"completions": comp})()})()
    llm.GeminiProvider._model_cooldowns.clear()
    return llm.GeminiProvider("key", "gemini-3.5-flash-lite", 4, client_factory=lambda **kw: client), comp


@pytest.fixture
def hedge(monkeypatch):
    monkeypatch.setattr(config, "LLM_HEDGE_AFTER_SECONDS", 0.2)
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 3)
    yield
    llm.GeminiProvider._model_cooldowns.clear()


def test_a_slow_first_model_is_overtaken_by_the_second(hedge):
    provider, comp = _provider(
        {
            "gemini-3.5-flash-lite": (2.0, "slow"),
            "gemini-3.1-flash-lite": (0.1, "fast"),
            "gemini-3.1-flash-lite-preview": (0.1, "fast"),
        }
    )
    t0 = time.perf_counter()
    assert provider.generate("sys", [{"role": "user", "content": "hi"}]) == "fast"
    assert time.perf_counter() - t0 < 1.0
    assert provider.last_model_used == "gemini-3.1-flash-lite"


def test_a_fast_first_model_does_not_start_a_second_call(hedge):
    provider, comp = _provider({"gemini-3.5-flash-lite": (0.05, "ok")})
    assert provider.generate("sys", [{"role": "user", "content": "hi"}]) == "ok"
    time.sleep(0.4)
    assert comp.started == ["gemini-3.5-flash-lite"]


def test_a_rate_limited_model_is_replaced_at_once_and_cooled_down(hedge):
    provider, comp = _provider(
        {
            "gemini-3.5-flash-lite": (0.0, Exception("Error code: 429 RESOURCE_EXHAUSTED")),
            "gemini-3.1-flash-lite": (0.05, "second"),
            "gemini-3.1-flash-lite-preview": (0.05, "third"),
        }
    )
    t0 = time.perf_counter()
    assert provider.generate("sys", [{"role": "user", "content": "hi"}]) == "second"
    assert time.perf_counter() - t0 < 0.19  # did not wait for the hedge delay
    assert "gemini-3.5-flash-lite" in llm.GeminiProvider._model_cooldowns


def test_when_every_model_fails_the_error_is_raised(hedge):
    boom = Exception("boom")
    provider, _ = _provider(
        {
            "gemini-3.5-flash-lite": (0.0, boom),
            "gemini-3.1-flash-lite": (0.0, boom),
            "gemini-3.1-flash-lite-preview": (0.0, boom),
        }
    )
    with pytest.raises(Exception, match="boom"):
        provider.generate("sys", [{"role": "user", "content": "hi"}])


def test_the_whole_call_is_still_bounded(monkeypatch):
    monkeypatch.setattr(config, "LLM_HEDGE_AFTER_SECONDS", 0.1)
    monkeypatch.setattr(config, "LLM_TIMEOUT_SECONDS", 1)
    provider, _ = _provider(
        {
            "gemini-3.5-flash-lite": (3.0, "late"),
            "gemini-3.1-flash-lite": (3.0, "late"),
            "gemini-3.1-flash-lite-preview": (3.0, "late"),
        }
    )
    t0 = time.perf_counter()
    with pytest.raises(TimeoutError):
        provider.generate("sys", [{"role": "user", "content": "hi"}])
    assert time.perf_counter() - t0 < 1.6
    llm.GeminiProvider._model_cooldowns.clear()


def test_after_a_model_failure_the_backup_search_makes_no_network_call(monkeypatch):
    from app.retrieval import Retriever

    monkeypatch.setattr(config, "HYBRID_RETRIEVAL_ENABLED", True)
    retriever = Retriever(load_entries())

    class Counting:
        calls = 0

        def embed_query(self, query):
            Counting.calls += 1
            return None

    retriever._embedding_client = Counting()
    if retriever._embedding_store is None or not retriever._embedding_store.is_valid:
        pytest.skip("embeddings unavailable")
    query = "tell me something unusual about banana spaceships"
    retriever.search(query)
    assert Counting.calls == 1  # normal request: the embedding lookup is used
    with llm.model_disabled():
        retriever.search(query)
    assert Counting.calls == 1  # model already failed: no second network call


def test_health_reports_how_many_stored_answers_loaded(monkeypatch):
    from app import main
    from fastapi.testclient import TestClient

    monkeypatch.setattr(config, "FAST_ANSWERS_ENABLED", True)
    monkeypatch.setattr(main, "_engine", None)
    monkeypatch.setattr(main, "_kb_load_error", None)
    with TestClient(main.app) as client:
        body = client.get("/health").json()
    assert body["fast_answers_loaded"] >= 50
