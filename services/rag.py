from pathlib import Path
from typing import Any

import chromadb
from chromadb.utils import embedding_functions

VECTORS_DIR = Path(__file__).parent.parent / "data" / "vectors"
_COLLECTION  = "maa_kb"


class RAGService:

    def __init__(
        self,
        persist_dir:        str | None = None,
        ephemeral:          bool       = False,
        embedding_function: Any | None = None,
    ):
        if ephemeral:
            self.client: chromadb.ClientAPI = chromadb.EphemeralClient()
        else:
            path = persist_dir or str(VECTORS_DIR)
            Path(path).mkdir(parents=True, exist_ok=True)
            self.client = chromadb.PersistentClient(path=path)

        self._ef = (
            embedding_function
            or embedding_functions.DefaultEmbeddingFunction()
        )
        self.collection = self.client.get_or_create_collection(
            name=_COLLECTION,
            embedding_function=self._ef,
        )

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------

    def index_kb(self, kb_loader: Any, force: bool = False):
        fingerprint = (
            kb_loader.get_kb_fingerprint()
            if hasattr(kb_loader, "get_kb_fingerprint")
            else ""
        )
        stored_hash = (self.collection.metadata or {}).get("kb_hash", "")
        if not force and self.is_indexed():
            if not fingerprint or stored_hash == fingerprint:
                return

        documents: list[str]  = []
        metadatas: list[dict] = []
        ids:       list[str]  = []

        for proc_meta in kb_loader.list_procedures():
            pid       = proc_meta["id"]
            procedure = kb_loader.load_procedure(pid)

            overview = (
                f"Procedure : {procedure['titre']}\n"
                f"Organismes : {', '.join(procedure.get('organisme', []))}\n"
                f"Duree estimee : {procedure.get('duree_est', '-')}\n"
                f"Description : {procedure.get('description', '')}\n"
            )
            documents.append(overview)
            metadatas.append(
                {"procedure_id": pid, "type": "overview", "step_id": 0}
            )
            ids.append(f"{pid}_overview")

            for step in procedure.get("etapes", []):
                step_doc = (
                    f"Etape {step['id']} - {step['titre']}\n"
                    f"Procedure : {procedure['titre']}\n"
                    f"Organisme : {step.get('organisme', '-')}\n"
                    f"Description : {step.get('description', '')}\n"
                    f"Documents requis : {', '.join(step.get('docs_requis', []))}\n"
                    f"Frais : {step.get('frais', 0)} MAD\n"
                    f"Delai : {step.get('delai', '-')}\n"
                )
                if step.get("lien_officiel"):
                    step_doc += f"Lien officiel : {step['lien_officiel']}\n"
                documents.append(step_doc)
                metadatas.append(
                    {"procedure_id": pid, "type": "step", "step_id": step["id"]}
                )
                ids.append(f"{pid}_step_{step['id']}")

            docs_list = procedure.get("documents_constitutifs", [])
            recs = procedure.get("recommandations", {})
            if docs_list or recs:
                guidance_lines = [f"Conseils et documents — {procedure['titre']}"]
                if docs_list:
                    guidance_lines.append("Documents constitutifs : " + ", ".join(docs_list))
                for k, v in recs.items():
                    guidance_lines.append(f"- {k} : {v}")
                documents.append("\n".join(guidance_lines))
                metadatas.append(
                    {"procedure_id": pid, "type": "guidance", "step_id": 0}
                )
                ids.append(f"{pid}_guidance")

        if documents:
            self.collection.upsert(
                documents=documents,
                metadatas=metadatas,
                ids=ids,
            )
            if fingerprint:
                try:
                    self.collection.modify(metadata={"kb_hash": fingerprint})
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def query(
        self,
        text:            str,
        n_results:       int        = 3,
        procedure_id:    str | None = None,
        include_uploads: bool       = True,
    ) -> str:
        count = self.collection.count()
        if count == 0:
            return ""

        chunks: list[str] = []
        kwargs: dict = {
            "query_texts": [text],
            "n_results":   min(n_results, count),
        }
        if procedure_id:
            kwargs["where"] = {"procedure_id": procedure_id}

        results = self.collection.query(**kwargs)
        if results and results.get("documents") and results["documents"][0]:
            chunks.extend(results["documents"][0])
        elif procedure_id:
            fallback = self.collection.query(
                query_texts=[text],
                n_results=min(n_results, count),
            )
            if fallback and fallback.get("documents") and fallback["documents"][0]:
                chunks.extend(fallback["documents"][0])

        if include_uploads:
            try:
                uploads = self.collection.query(
                    query_texts=[text],
                    n_results=min(2, count),
                    where={"type": "upload"},
                )
                if uploads and uploads.get("documents") and uploads["documents"][0]:
                    for doc in uploads["documents"][0]:
                        if doc not in chunks:
                            chunks.append(doc)
            except Exception:
                pass

        return "\n---\n".join(chunks)

    # ------------------------------------------------------------------
    # Utils
    # ------------------------------------------------------------------

    def index_document(self, doc_id: str, chunks: list[str], filename: str = "") -> int:
        """Index chunks from a user-uploaded document. Returns number of chunks indexed."""
        if not chunks:
            return 0
        ids       = [f"upload_{doc_id}_chunk_{i}" for i in range(len(chunks))]
        metadatas = [
            {"type": "upload", "filename": filename, "chunk": i}
            for i in range(len(chunks))
        ]
        self.collection.upsert(documents=chunks, metadatas=metadatas, ids=ids)
        return len(chunks)

    def is_indexed(self) -> bool:
        return self.collection.count() > 0

    def count(self) -> int:
        return self.collection.count()
