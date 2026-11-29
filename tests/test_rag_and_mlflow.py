import json
from chromadb import Documents, EmbeddingFunction, Embeddings

from services.kb_loader import KBLoader
from services.mlflow_tracker import MLflowTracker
from services.pdf_reader import chunk_text
from services.rag import RAGService


class DummyEmbeddingFunction(EmbeddingFunction):
    def __init__(self):
        pass

    @staticmethod
    def name() -> str:
        return "dummy_test_ef"

    def __call__(self, input: Documents) -> Embeddings:
        embeddings = []
        for text in input:
            low = text.lower()
            embeddings.append([
                float(len(low) % 17),
                float(low.count("sarl") + low.count("ompic")),
                float(low.count("cnss") + low.count("dgi")),
                float(low.count("upload") + low.count("bail")),
            ])
        return embeddings


def test_rag_auto_reindexes_on_kb_change_and_queries_uploads(tmp_path):
    kb_file = tmp_path / "proc.json"
    kb_file.write_text(json.dumps({
        "id": "proc",
        "titre": "Test Proc",
        "description": "Description initiale",
        "organisme": ["OMPIC"],
        "duree_est": "2 jours",
        "etapes": [{"id": 1, "titre": "Etape 1", "description": "Frais 200 MAD", "docs_requis": ["CIN"], "frais": 200}],
        "recommandations": {"astuce": "Conseil initial"},
    }), encoding="utf-8")

    loader = KBLoader(kb_dir=str(tmp_path))
    rag = RAGService(ephemeral=True, embedding_function=DummyEmbeddingFunction())
    rag.index_kb(loader)
    first_count = rag.count()
    assert first_count == 3  # overview + 1 step + guidance

    kb_file.write_text(json.dumps({
        "id": "proc",
        "titre": "Test Proc v2",
        "description": "Description mise a jour",
        "organisme": ["OMPIC"],
        "duree_est": "1 jour",
        "etapes": [
            {"id": 1, "titre": "Etape 1", "description": "Frais 200 MAD", "docs_requis": ["CIN"], "frais": 200},
            {"id": 2, "titre": "Etape 2", "description": "Depot", "docs_requis": [], "frais": 0},
        ],
    }), encoding="utf-8")

    rag.index_kb(loader)
    assert rag.count() == 4  # overview + 2 steps + guidance

    chunks = chunk_text(" ".join(["bail commercial casablanca"] * 30), chunk_size=20, overlap=5)
    added = rag.index_document("doc1", chunks, filename="bail.pdf")
    assert added > 0

    out = rag.query("bail commercial", n_results=2, procedure_id="proc")
    assert "bail commercial" in out


def test_mlflow_tracker_concurrent_instances_do_not_collide(tmp_path):
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    t1 = MLflowTracker(tracking_uri=uri)
    t2 = MLflowTracker(tracking_uri=uri)

    r1 = t1.start_session("11111111-1111-1111-1111-111111111111", llm_model="m1")
    r2 = t2.start_session("22222222-2222-2222-2222-222222222222", llm_model="m2")

    assert r1 != r2
    t1.log_response(120.5, intent="sarl_au", step=1)
    t2.log_response(85.0, intent="cnss", step=1)
    t1.end_session(completed=True)
    assert not t1.is_active()
    assert t2.is_active()
    t2.end_session(completed=False)
    assert not t2.is_active()
