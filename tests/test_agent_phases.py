from agent.core import AgentCore, SKIPPED_VALUE
from data import db
from services.kb_loader import KBLoader
from services.session_manager import SessionManager


class StubContext:
    procedure_id = None

    def add_message(self, role, content):
        pass


class StubSessionManager:
    def __init__(self):
        self.saved_messages = []

    def create_session(self):
        return "session-1"

    def save_message(self, session_id, role, content):
        self.saved_messages.append((session_id, role, content))


class StubTracker:
    def start_session(self, *args, **kwargs):
        pass

    def log_response(self, **kwargs):
        pass

    def log_progress(self, **kwargs):
        pass

    def end_session(self, **kwargs):
        pass

    def is_active(self):
        return True


class StubPlanner:
    plan = []

    def is_complete(self):
        return True


class FakeLLM:
    def __init__(self, reply="Réponse LLM", stream_chunks=None):
        self.model = "fake-model"
        self.reply = reply
        self.stream_chunks = stream_chunks or [reply]
        self.calls = []

    def chat(self, messages, system_prompt="", temperature=0.7, max_tokens=1000):
        self.calls.append((messages, system_prompt, temperature))
        return self.reply

    def chat_stream(self, messages, system_prompt="", temperature=0.7, max_tokens=1000):
        self.calls.append((messages, system_prompt, temperature))
        for c in self.stream_chunks:
            yield c


class StubRAG:
    def __init__(self, result="Frais : 230 MAD pour le certificat négatif OMPIC."):
        self.result = result

    def index_kb(self, *args, **kwargs):
        pass

    def query(self, *args, **kwargs):
        return self.result


def _make_agent(tmp_path, monkeypatch, llm=None, rag=None):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "sessions.db")
    db.init_db()
    return AgentCore(
        kb_loader=KBLoader(),
        llm=llm or FakeLLM(),
        rag=rag or StubRAG(),
        session_mgr=SessionManager(),
        tracker=StubTracker(),
    )


def test_respond_runs_collection_then_completion_and_persists_response():
    agent = AgentCore.__new__(AgentCore)
    agent.session_id = None
    agent.session_mgr = StubSessionManager()
    agent.tracker = StubTracker()
    agent.llm = type("StubLLM", (), {"model": "test"})()
    agent.context = StubContext()
    agent.planner = StubPlanner()
    agent._in_recommendation = False
    agent._pending_procedure = None
    agent._call_count = 0
    agent.current_phase = lambda: "collect"
    calls = []
    agent.collect_phase = lambda message: calls.append(("collect", message)) or ""
    agent.complete_phase = lambda message="": calls.append(("complete", message)) or "finished"

    response = agent.respond("final answer")

    assert response == "finished"
    assert calls == [("collect", "final answer"), ("complete", "")]
    assert agent.session_mgr.saved_messages == [
        ("session-1", "user", "final answer"),
        ("session-1", "assistant", "finished"),
    ]


def test_hybrid_routing_uses_llm_when_keywords_miss(tmp_path, monkeypatch):
    llm = FakeLLM(reply="ompic")
    agent = _make_agent(tmp_path, monkeypatch, llm=llm)

    resp = agent.respond("Je souhaite protéger le logo de mon projet")
    assert agent._pending_procedure == "ompic"
    assert "Dépôt de marque à l'OMPIC" in resp


def test_side_question_and_validation_during_collect(tmp_path, monkeypatch):
    llm = FakeLLM(reply="Le certificat négatif coûte 230 MAD.", stream_chunks=["Le certificat ", "coûte 230 MAD."])
    agent = _make_agent(tmp_path, monkeypatch, llm=llm)

    agent.respond("Je veux créer une SARL AU")
    agent.respond("Oui, je confirme")

    # Side question should be answered via RAG without consuming nom_complet
    streamed = []
    q_resp = agent.respond("Combien coûte le certificat négatif ?", on_token=streamed.append)
    assert "230 MAD" in q_resp
    assert "nom complet" in q_resp.lower()
    assert "nom_complet" not in agent.context.collected_info
    assert streamed

    # Valid name, then invalid CIN rejected
    agent.respond("Yassine Zairi")
    bad_cin = agent.respond("12")
    assert "CIN" in bad_cin
    assert "cin" not in agent.context.collected_info

    # Valid CIN normalized and undo/skip + checklist persistence work
    agent.respond("ab 123456")
    assert agent.context.collected_info["cin"] == "AB123456"

    agent.toggle_doc("CIN copie certifiée")
    saved_id = agent.session_id

    restored = _make_agent(tmp_path, monkeypatch)
    assert restored.restore_session(saved_id) is True
    assert "CIN copie certifiée" in restored._checked_docs
    assert restored.context.collected_info["cin"] == "AB123456"

    restored.respond("passer")
    assert restored.context.collected_info["adresse"] == SKIPPED_VALUE
    restored.respond("modifier")
    assert "adresse" not in restored.context.collected_info
