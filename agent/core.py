import json
import re
import time
from typing import Callable

from agent.context import ContextManager
from agent.planner import Planner
from agent.validators import validate_field
from services.kb_loader import KBLoader
from services.llm import LLMService
from services.mlflow_tracker import MLflowTracker
from services.recommender import Recommender
from services.rag import RAGService
from services.session_manager import SessionManager

_POSITIVE_WORDS = {
    "oui", "yes", "ok", "d'accord", "daccord", "commence", "commencer",
    "commencons", "demarrer", "demarrons", "go", "parfait", "super",
    "confirme", "confirmer",
}
_POSITIVE_PHRASES = ("bien sur", "allons-y", "allons y")
_NEGATIVE_WORDS = {"non", "pas", "autre", "annuler", "annule"}

_UNDO_COMMANDS = {
    "modifier", "modifier ma reponse", "modifier ma reponse precedente",
    "corriger", "corriger ma reponse", "retour",
}
_UNKNOWN_COMMANDS = {"je ne sais pas", "je sais pas", "aucune idee", "je ne connais pas"}
_SKIP_COMMANDS = {"passer", "passer cette question", "sauter", "plus tard"}
_RESUME_PATTERN = re.compile(r"^\s*repr(?:endre|ise)\s+([0-9a-f-]{36})\s*$", re.IGNORECASE)

_QUESTION_STARTERS = (
    "c'est quoi", "cest quoi", "qu'est-ce", "quest-ce", "qu est-ce",
    "comment ", "combien ", "pourquoi ", "est-ce que", "est ce que",
    "faut-il", "faut il", "peut-on", "peut on", "dois-je", "dois je",
    "ou ", "où ", "quel est ", "quelle est ", "quels sont ", "quelles sont ",
    "explique", "aide", "a quoi sert", "à quoi sert",
)

SKIPPED_VALUE = "À compléter"

_DISCLAIMER = (
    "> ⚠️ MAA est un guide indicatif : il ne remplace ni un conseil juridique ni "
    "l'organisme compétent. Vérifiez les pièces, délais et frais auprès des sources "
    "officielles avant toute démarche."
)
_PRIVACY_NOTICE = (
    "> 🔒 **Confidentialité** — Pour préparer votre plan, je vais vous demander quelques "
    "informations (identité, adresse, entreprise). Elles sont enregistrées dans la base "
    "locale de l'application et la conversation est transmise au modèle de langage "
    "configuré pour rédiger les réponses. Vous pouvez passer une question ou demander "
    "la suppression des données applicatives en écrivant **supprimer mes données**. "
    "Cela n'efface pas l'historique déjà affiché ni les éventuelles copies techniques du "
    "fournisseur de modèle."
)


class AgentCore:

    def __init__(
        self,
        kb_loader: KBLoader | None = None,
        llm: LLMService | None = None,
        rag: RAGService | None = None,
        session_mgr: SessionManager | None = None,
        tracker: MLflowTracker | None = None,
    ):
        self.kb_loader:          KBLoader        = kb_loader or KBLoader()
        self.planner:            Planner         = Planner(kb_loader=self.kb_loader)
        self.context:            ContextManager  = ContextManager()
        self.llm:                LLMService      = llm or LLMService()
        self.recommender:        Recommender     = Recommender()
        self.session_mgr:        SessionManager  = session_mgr or SessionManager()
        self.session_id:         str | None      = None
        self._in_recommendation: bool            = False
        self._pending_procedure: str | None      = None
        self._last_decision:     dict            = {}
        self._answers:           list[dict]      = []
        self._checked_docs:      set[str]        = set()
        self.rag:                RAGService      = rag or RAGService()
        try:
            self.rag.index_kb(self.kb_loader)
        except Exception:
            pass
        self.tracker:            MLflowTracker   = tracker or MLflowTracker()
        self._call_count:        int             = 0

    # ------------------------------------------------------------------
    # LLM call helper (supports optional real token streaming)
    # ------------------------------------------------------------------

    def _chat(
        self,
        messages: list[dict],
        system_prompt: str = "",
        on_token: Callable[[str], None] | None = None,
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        if on_token is not None and hasattr(self.llm, "chat_stream"):
            chunks: list[str] = []
            for delta in self.llm.chat_stream(
                messages,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                chunks.append(delta)
                on_token(delta)
            return "".join(chunks)
        return self.llm.chat(
            messages,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def start_turn(self, user_message: str) -> float:
        if not self.session_id:
            self.session_id = self.session_mgr.create_session()
            try:
                self.tracker.start_session(
                    self.session_id,
                    lang=getattr(self, "_lang", "fr"),
                    llm_model=self.llm.model,
                )
            except Exception:
                pass

        self.context.add_message("user", user_message)
        self.session_mgr.save_message(self.session_id, "user", user_message)
        return time.perf_counter()

    def current_phase(self) -> str:
        if self._in_recommendation:
            return "recommend"
        if self._pending_procedure:
            return "confirm"
        if not self.planner.plan:
            return "route"
        if not self.planner.is_complete():
            return "collect"
        return "complete"

    def route_phase(self, message: str, on_token: Callable[[str], None] | None = None) -> str:
        resume = _RESUME_PATTERN.match(message)
        if resume:
            return self._handle_resume(resume.group(1).lower())
        return self._handle_first_message(message, on_token=on_token)

    def recommend_phase(self, message: str, on_token: Callable[[str], None] | None = None) -> str:
        response = self._handle_recommendation_collection(message, on_token=on_token)
        if not self._last_decision or self._last_decision.get("handler") not in ("question_rag", "validation"):
            self._last_decision = {
                "handler": "recommandation",
                "raison": "Collecte du profil pour recommander une forme juridique",
                "rag_chunks": 0,
            }
        return response

    def confirm_phase(self, message: str, on_token: Callable[[str], None] | None = None) -> str:
        response = self._handle_procedure_confirmation(message)
        self._last_decision = {
            "handler": "confirmation",
            "raison": "Confirmation du démarrage de la procédure recommandée",
            "rag_chunks": 0,
        }
        return response

    def collect_phase(self, message: str, on_token: Callable[[str], None] | None = None) -> str:
        response = self._handle_collection(message, finalize=False, on_token=on_token)
        if self.planner.is_complete():
            self._last_decision = {
                "handler": "collecte",
                "raison": "Dernière information collectée",
                "rag_chunks": 0,
            }
        return response

    def complete_phase(self, message: str = "", on_token: Callable[[str], None] | None = None) -> str:
        if message and getattr(self, "_answers", None) and self._detect_command(message) == "undo":
            return self._undo_last_answer()
        if message and self._is_side_question(message):
            return self._answer_side_question(message, on_token=on_token, include_current_question=False)
        return self._handle_completion(on_token=on_token)

    def finish_turn(self, response: str, started_at: float) -> str:
        _elapsed_ms = (time.perf_counter() - started_at) * 1000
        self._call_count += 1

        try:
            self.tracker.log_response(
                response_time_ms=_elapsed_ms,
                intent=self.context.procedure_id,
                step=self._call_count,
            )
            if self.planner.plan:
                self.tracker.log_progress(
                    progress=self.planner.progress(),
                    steps_done=int(self.planner.progress() * len(self.planner.plan)),
                    steps_total=len(self.planner.plan),
                    step=self._call_count,
                )
        except Exception:
            pass

        self.context.add_message("assistant", response)
        self.session_mgr.save_message(self.session_id, "assistant", response)

        if self.context.procedure_id:
            self.session_mgr.update_session(
                self.session_id, procedure_id=self.context.procedure_id
            )
        if self.planner.plan:
            self._sync_steps_to_db()
        self._persist_state()

        return response

    def respond(self, user_message: str, on_token: Callable[[str], None] | None = None) -> str:
        started_at = self.start_turn(user_message)
        phase = self.current_phase()
        self._last_decision = {}

        if on_token is not None:
            phase_handler = {
                "route": lambda m: self.route_phase(m, on_token=on_token),
                "recommend": lambda m: self.recommend_phase(m, on_token=on_token),
                "confirm": lambda m: self.confirm_phase(m, on_token=on_token),
                "collect": lambda m: self.collect_phase(m, on_token=on_token),
                "complete": lambda m: self.complete_phase(m, on_token=on_token),
            }[phase]
        else:
            phase_handler = {
                "route": self.route_phase,
                "recommend": self.recommend_phase,
                "confirm": self.confirm_phase,
                "collect": self.collect_phase,
                "complete": self.complete_phase,
            }[phase]

        response = phase_handler(user_message)
        if phase == "collect" and self.planner.is_complete():
            response = (
                self.complete_phase(on_token=on_token)
                if on_token is not None
                else self.complete_phase()
            )
        return self.finish_turn(response, started_at)

    # ------------------------------------------------------------------
    # Checklist state for ProcedureTracker
    # ------------------------------------------------------------------

    def toggle_doc(self, doc_name: str) -> bool:
        """Toggle a document in the user's preparation checklist and persist."""
        if doc_name in self._checked_docs:
            self._checked_docs.remove(doc_name)
            checked = False
        else:
            self._checked_docs.add(doc_name)
            checked = True
        self._persist_state()
        return checked

    # ------------------------------------------------------------------
    # Persistence — sauvegarde, reprise et suppression
    # ------------------------------------------------------------------

    def export_state(self) -> dict:
        return {
            "procedure_id": self.context.procedure_id,
            "planner": self.planner.export_state(),
            "collected_info": dict(self.context.collected_info),
            "answers": list(self._answers),
            "pending_procedure": self._pending_procedure,
            "in_recommendation": self._in_recommendation,
            "recommender": dict(self.recommender.collected),
            "checked_docs": sorted(self._checked_docs),
        }

    def _persist_state(self):
        if not self.session_id:
            return
        if not (self.planner.plan or self._pending_procedure or self._in_recommendation):
            return
        self.session_mgr.save_agent_state(
            self.session_id, json.dumps(self.export_state(), ensure_ascii=False)
        )

    def restore_session(self, session_id: str) -> bool:
        session = self.session_mgr.get_session(session_id)
        if not session or not session.get("agent_state"):
            return False
        try:
            state = json.loads(session["agent_state"])
            planner = Planner(kb_loader=self.kb_loader)
            planner.restore_state(state.get("planner", {}))
        except (ValueError, KeyError, FileNotFoundError):
            return False

        self.planner = planner
        self.context = ContextManager()
        self.context.procedure_id = state.get("procedure_id")
        self.context.collected_info = dict(state.get("collected_info", {}))
        for msg in self.session_mgr.get_messages(session_id):
            self.context.add_message(msg["role"], msg["content"])
        self.recommender = Recommender()
        self.recommender.collected = dict(state.get("recommender", {}))
        self._in_recommendation = bool(state.get("in_recommendation"))
        self._pending_procedure = state.get("pending_procedure")
        self._answers = list(state.get("answers", []))
        self._checked_docs = set(state.get("checked_docs", []))
        self.session_id = session_id
        self.session_mgr.update_session(session_id, status="active")
        if not self.tracker.is_active():
            try:
                self.tracker.start_session(
                    session_id,
                    procedure_id=self.context.procedure_id,
                    lang=getattr(self, "_lang", "fr"),
                    llm_model=self.llm.model,
                )
            except Exception:
                pass
        return True

    def end_session(self):
        """Close SQLite session and terminate MLflow run cleanly."""
        if self.session_id:
            try:
                self.session_mgr.close_session(self.session_id)
            except Exception:
                pass
        try:
            self.tracker.end_session(completed=self.planner.is_complete())
        except Exception:
            pass

    def delete_session_data(self):
        """Erase everything stored for the current session and start afresh."""
        if self.session_id:
            self.session_mgr.delete_session(self.session_id)
            self.session_id = None
        self.reset()

    def _handle_resume(self, code: str) -> str:
        temporary_id = self.session_id
        if not self.restore_session(code):
            self._last_decision = {
                "handler": "reprise",
                "raison": "Code de reprise introuvable",
                "rag_chunks": 0,
            }
            return (
                "Je ne trouve aucune démarche enregistrée avec ce code. "
                "Vérifiez-le, ou décrivez la démarche que vous souhaitez commencer."
            )
        if temporary_id and temporary_id != code:
            self.session_mgr.delete_session(temporary_id)
        self._last_decision = {
            "handler": "reprise",
            "raison": "Démarche enregistrée retrouvée et rechargée",
            "rag_chunks": 0,
        }

        if self._in_recommendation:
            next_q = self.recommender.get_next_question()
            label = next_q[1] if next_q else ""
            return f"🔄 **Analyse de profil reprise.**\n\n{label}"
        if self._pending_procedure:
            return (
                "🔄 **Démarche retrouvée — elle n'avait pas encore démarré.**\n\n"
                + self._procedure_overview(self._pending_procedure)
            )
        if self.planner.is_complete():
            return self._handle_completion()

        titre = self.planner.procedure.get("titre", "")
        lines = [
            f"🔄 **Démarche reprise : {titre}** — "
            f"{round(self.planner.progress() * 100)} % de la démarche.",
        ]
        collected = self._collected_lines()
        if collected:
            lines += ["", "Informations déjà fournies :", *collected]
        lines += ["", self._question_text()]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Présentation — récapitulatif, sources, questions
    # ------------------------------------------------------------------

    def _sources_block(self, procedure: dict) -> str:
        lines = []
        sources = self.kb_loader.get_sources(procedure)
        if sources:
            lines.append("**Sources officielles**")
            lines += [f"- [{s['label']}]({s['url']})" for s in sources]
            lines.append("")
        verified = procedure.get("derniere_verification") or "non renseignée"
        lines += [f"_Dernière vérification des données : {verified}_", "", _DISCLAIMER]
        return "\n".join(lines)

    def _resume_code_note(self) -> str:
        if not self.session_id:
            return ""
        return (
            f"🔑 **Code de reprise** : `{self.session_id}` — gardez-le privé. "
            "Dans une nouvelle conversation, écrivez `reprendre` suivi de ce code."
        )

    def _procedure_overview(self, procedure_id: str) -> str:
        proc  = self.kb_loader.load_procedure(procedure_id)
        frais = proc.get("frais_est", {})
        lines = [
            f"### {proc['titre']}",
            proc.get("description", ""),
            "",
            f"- **Organismes** : {', '.join(proc.get('organisme', [])) or '—'}",
            f"- **Durée estimée** : {proc.get('duree_est', '—')}",
            f"- **Frais estimés** : {frais.get('min', 0)}–{frais.get('max', 0)} MAD",
            "",
            "**Étapes**",
        ]
        for etape in proc.get("etapes", []):
            organisme = etape.get("organisme", "—")
            suffix = f" — {organisme}" if organisme and organisme != "—" else ""
            lines.append(f"{etape['id']}. {etape['titre']}{suffix}")
        documents = proc.get("documents_constitutifs", [])
        if documents:
            lines += ["", "**Documents à préparer**"]
            lines += [f"- {doc}" for doc in documents]
        lines += [
            "",
            self._sources_block(proc),
            "",
            _PRIVACY_NOTICE,
        ]
        resume_note = self._resume_code_note()
        if resume_note:
            lines += ["", resume_note]
        lines += ["", "**Souhaitez-vous démarrer cette démarche ?**"]
        return "\n".join(lines)

    def _question_text(self) -> str:
        current_step = self.planner.current_step()
        next_label   = self.planner.missing_info_label()
        if not current_step or not next_label:
            return ""
        step_label = f"Étape {current_step['id']}/{len(self.planner.plan)} — {current_step['titre']}"
        docs_requis = current_step.get("docs_requis", [])
        docs_note   = (
            f"\n\n> 📄 À préparer : {', '.join(docs_requis)}"
            if docs_requis else ""
        )
        return f"**{step_label}**\n\n{next_label} ?{docs_note}"

    def _collected_lines(self) -> list[str]:
        return [
            f"- {key.replace('_', ' ').capitalize()} : {value}"
            for step in self.planner.plan
            for key, value in step.get("infos_collectees", {}).items()
        ]

    # ------------------------------------------------------------------
    # Commandes & Q&A RAG pendant la collecte
    # ------------------------------------------------------------------

    def _detect_command(self, message: str) -> str | None:
        if message.strip() == "?":
            return "unknown"
        text = re.sub(r"[^\w\s]", "", self.kb_loader._normalize(message)).strip()
        text = re.sub(r"\s+", " ", text)
        if text in _UNDO_COMMANDS:
            return "undo"
        if text in _UNKNOWN_COMMANDS:
            return "unknown"
        if text in _SKIP_COMMANDS:
            return "skip"
        return None

    def _is_side_question(self, message: str) -> bool:
        stripped = message.strip()
        if not stripped:
            return False
        if "?" in stripped and len(stripped) > 2:
            return True
        norm = self.kb_loader._normalize(stripped)
        return any(norm.startswith(prefix) for prefix in _QUESTION_STARTERS)

    def _answer_side_question(
        self,
        message: str,
        on_token: Callable[[str], None] | None = None,
        include_current_question: bool = True,
    ) -> str:
        proc_id = self.context.procedure_id
        rag_context = self.rag.query(message, n_results=3, procedure_id=proc_id)
        rag_chunks = len(rag_context.split("---")) if rag_context else 0

        self._last_decision = {
            "handler": "question_rag",
            "raison": "Question annexe détectée — réponse sourcée par RAG sans modifier l'avancement",
            "rag_chunks": rag_chunks,
        }

        proc_title = self.planner.procedure.get("titre", "") if self.planner.procedure else ""
        system = (
            "Tu es MAA, assistant administratif marocain expert. "
            "L'utilisateur pose une question en cours de démarche. "
            + (f"Démarche en cours : {proc_title}.\n" if proc_title else "")
            + (f"Extraits de la base de connaissances :\n{rag_context}\n\n" if rag_context else "")
            + "Réponds de manière précise, concise (3 à 6 lignes max) et en français, "
            "en t'appuyant uniquement sur les extraits fournis si la question porte sur des frais, délais ou pièces. "
            "Si une information précise manque dans les extraits, indique de vérifier sur le site officiel."
        )
        try:
            answer = self._chat(
                self.context.get_history_for_llm(),
                system,
                on_token=on_token,
                temperature=0.3,
                max_tokens=450,
            )
        except Exception:
            answer = (
                rag_context
                if rag_context
                else "Je n'ai pas pu contacter le modèle pour répondre à cette question."
            )

        if include_current_question:
            question = self._question_text()
            if question:
                suffix = f"\n\n---\n\n{question}"
                if on_token is not None:
                    on_token(suffix)
                return f"{answer}{suffix}"
        return answer

    def _undo_last_answer(self) -> str:
        if not self._answers:
            self._last_decision = {
                "handler": "correction",
                "raison": "Aucune réponse à modifier",
                "rag_chunks": 0,
            }
            return "Il n'y a pas encore de réponse à modifier.\n\n" + self._question_text()
        last = self._answers.pop()
        self.planner.remove_info(last["step_id"], last["key"])
        self.context.collected_info.pop(last["key"], None)
        if self.session_id:
            self.session_mgr.delete_collected_info(
                self.session_id, last["step_id"], last["key"]
            )
        self._last_decision = {
            "handler": "correction",
            "raison": "Réponse précédente effacée — la question est reposée",
            "rag_chunks": 0,
        }
        return "↩️ Votre réponse précédente a été effacée.\n\n" + self._question_text()

    def _explain_current_question(self) -> str:
        current_step = self.planner.current_step()
        missing_label = self.planner.missing_info_label() or ""
        rag_context = self.rag.query(
            f"{current_step.get('titre', '')} {missing_label}",
            n_results=2,
            procedure_id=self.context.procedure_id,
        )
        rag_chunks = len(rag_context.split("---")) if rag_context else 0
        self._last_decision = {
            "handler": "aide",
            "raison": "Explication de l'information demandée (enrichie par RAG)",
            "rag_chunks": rag_chunks,
        }
        extra = f"\n\n> 📚 Contexte officiel :\n> {rag_context.splitlines()[0]}" if rag_context else ""
        return (
            f"ℹ️ Cette information sert à l'étape « {current_step['titre']} » : "
            f"{current_step.get('description', '')}{extra}\n\n"
            "Si vous ne l'avez pas encore, écrivez **passer** : elle sera notée "
            f"« {SKIPPED_VALUE} » dans votre plan et vous pourrez la renseigner plus tard.\n\n"
            + self._question_text()
        )

    @staticmethod
    def _is_confirmation(message: str) -> bool:
        text  = KBLoader._normalize(message)
        words = set(re.findall(r"[a-z']+", text))
        if words & _NEGATIVE_WORDS:
            return False
        return bool(words & _POSITIVE_WORDS) or any(p in text for p in _POSITIVE_PHRASES)

    # ------------------------------------------------------------------
    # Trace helper
    # ------------------------------------------------------------------

    def _plan_snapshot(self) -> list[dict]:
        """Return a JSON-serialisable snapshot of the current plan."""
        return [
            {k: (v.value if k == "statut" else v) for k, v in step.items()}
            for step in self.planner.plan
        ]

    # ------------------------------------------------------------------
    # Phase 0 — Routing (Keywords + LLM fallback)
    # ------------------------------------------------------------------

    def _classify_intent_with_llm(self, procedures: list[dict]) -> str:
        valid_ids = {p["id"] for p in procedures} | {"recommandation", "unknown"}
        catalog = "\n".join(f"- {p['id']}: {p['titre']} — {p['description']}" for p in procedures)
        system = (
            "Tu es un classificateur d'intentions pour l'assistant administratif marocain MAA.\n"
            "Choisis EXACTEMENT un identifiant parmi :\n"
            f"{catalog}\n"
            "- recommandation: l'utilisateur veut créer une entreprise ou choisir un statut juridique sans préciser lequel\n"
            "- unknown: demande hors sujet ou trop vague\n"
            "Réponds uniquement par l'identifiant exact (ex: sarl_au, auto_entrepreneur, recommandation, unknown)."
        )
        try:
            raw = self.llm.chat(
                self.context.get_history_for_llm(),
                system_prompt=system,
                temperature=0.0,
                max_tokens=20,
            )
            cleaned = re.sub(r"[^a-z_]", "", raw.lower().strip())
            if cleaned in valid_ids:
                return cleaned
            for vid in valid_ids:
                if vid in raw.lower():
                    return vid
        except Exception:
            pass
        return "unknown"

    def _handle_first_message(
        self,
        message: str,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        procedures = self.kb_loader.list_procedures()
        procedure_id = self.kb_loader.detect_intent(message)
        via_llm = False
        if procedure_id == "unknown":
            procedure_id = self._classify_intent_with_llm(procedures)
            via_llm = procedure_id != "unknown"

        if procedure_id == "recommandation":
            self._in_recommendation = True
            _, first_label = self.recommender.get_next_question()
            self._last_decision = {
                "handler": "recommandation",
                "raison": (
                    "Intention générique détectée (classification LLM)"
                    if via_llm
                    else "Intention générique détectée — collecte du profil pour recommandation"
                ),
                "rag_chunks": 0,
                "etape_courante": None,
                "champs_manquants": [first_label],
                "infos_collectees": {},
                "plan_snapshot": [],
            }
            system = (
                "Tu es MAA. INSTRUCTIONS STRICTES : "
                "1) Une seule phrase courte (max 8 mots) pour accueillir. "
                f"2) Pose uniquement cette question : '{first_label}' "
                "INTERDIT : expliquer les statuts juridiques, lister des options, écrire plus de 2 lignes. "
                "Réponds en français."
            )
            response = self._chat(self.context.get_history_for_llm(), system, on_token=on_token)
            resume_note = self._resume_code_note()
            if resume_note:
                suffix = f"\n\n{_PRIVACY_NOTICE}\n\n{resume_note}"
                if on_token is not None:
                    on_token(suffix)
                return f"{response}{suffix}"
            return response

        if procedure_id == "unknown":
            rag_context = self.rag.query(message, n_results=2)
            rag_chunks = len(rag_context.split("---")) if rag_context else 0
            self._last_decision = {
                "handler": "clarification",
                "raison": "Intention non reconnue — demande de clarification avec liste des démarches",
                "rag_chunks": rag_chunks,
                "etape_courante": None,
                "champs_manquants": [],
                "infos_collectees": {},
                "plan_snapshot": [],
            }
            proc_list = "\n".join(f"- **{p['titre']}**" for p in procedures)
            return self._chat(
                messages=self.context.get_history_for_llm(),
                system_prompt=(
                    "Tu es MAA, assistant administratif marocain. "
                    "L'utilisateur n'a pas encore précisé une démarche couverte.\n"
                    f"Démarches disponibles :\n{proc_list}\n"
                    + (f"Contexte RAG éventuel :\n{rag_context}\n" if rag_context else "")
                    + "INSTRUCTIONS : S'il pose une question générale administrative, réponds-y brièvement, "
                    "puis demande-lui quelle démarche ci-dessus il souhaite démarrer (ou s'il veut une recommandation de statut). "
                    "Sois clair, structuré et réponds en français."
                ),
                on_token=on_token,
            )

        self._pending_procedure = procedure_id
        self._last_decision = {
            "handler": "récapitulatif",
            "raison": (
                "Démarche identifiée par classification LLM — récapitulatif présenté"
                if via_llm
                else "Démarche identifiée — récapitulatif présenté avant confirmation"
            ),
            "rag_chunks": 0,
            "etape_courante": None,
            "champs_manquants": [],
            "infos_collectees": {},
            "plan_snapshot": [],
        }
        return self._procedure_overview(procedure_id)

    # ------------------------------------------------------------------
    # Phase 1 — Smart Recommendations (collecte profil)
    # ------------------------------------------------------------------

    def _handle_recommendation_collection(
        self,
        message: str,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        if self._is_side_question(message):
            resp = self._answer_side_question(message, on_token=on_token, include_current_question=False)
            next_q = self.recommender.get_next_question()
            if next_q:
                suffix = f"\n\n---\n\n{next_q[1]}"
                if on_token is not None:
                    on_token(suffix)
                return f"{resp}{suffix}"
            return resp

        next_q = self.recommender.get_next_question()
        if next_q:
            key, label = next_q
            is_valid, err = self.recommender.validate_answer(key, message)
            if not is_valid:
                self._last_decision = {
                    "handler": "validation",
                    "raison": f"Réponse invalide pour '{key}' lors de la recommandation",
                    "rag_chunks": 0,
                }
                return f"⚠️ {err}\n\n{label}"
            self.recommender.record(key, message)

        if self.recommender.is_profile_complete():
            self._in_recommendation = False
            result   = self.recommender.analyze()
            rec_text = self.recommender.format_recommendation()

            if result["procedure_id"]:
                self._pending_procedure = result["procedure_id"]
                system = (
                    "Tu es MAA, assistant administratif marocain expert. "
                    f"Voici l'analyse du profil utilisateur :\n{rec_text}\n"
                    "Présente cette recommandation de manière claire et enthousiaste. "
                    "Explique en 2-3 phrases pourquoi c'est le meilleur choix pour son profil. "
                    "Dis-lui que MAA peut le guider dans toute la procédure "
                    "et demande-lui s'il veut commencer maintenant. Réponds en français."
                )
            else:
                system = (
                    "Tu es MAA, assistant administratif marocain expert. "
                    f"Voici l'analyse du profil utilisateur :\n{rec_text}\n"
                    "Présente cette recommandation clairement. "
                    "Informe l'utilisateur que MAA ne couvre pas encore ce statut "
                    "mais l'orientera vers les ressources officielles. "
                    "Propose-lui de l'aider pour une autre démarche. Réponds en français."
                )
            response = self._chat(self.context.get_history_for_llm(), system, on_token=on_token)
            if result["procedure_id"]:
                overview = "\n\n---\n\n" + self._procedure_overview(result["procedure_id"])
                if on_token is not None:
                    on_token(overview)
                response += overview
            return response

        next_q = self.recommender.get_next_question()
        if next_q:
            _, label = next_q
            system = (
                "Tu es MAA. Tu collectes le profil pour recommander la meilleure forme juridique. "
                f"Pose la question suivante de manière naturelle : '{label}'. "
                "Sois bref et encourageant. Réponds en français."
            )
            return self._chat(self.context.get_history_for_llm(), system, on_token=on_token)

        return "Analyse en cours…"

    # ------------------------------------------------------------------
    # Phase 2 — Confirmation de procédure post-recommandation
    # ------------------------------------------------------------------

    def _handle_procedure_confirmation(self, message: str) -> str:
        procedure_id            = self._pending_procedure
        self._pending_procedure = None

        if not self._is_confirmation(message):
            return (
                "D'accord, cette démarche n'a pas été démarrée. "
                "Décrivez-moi la démarche qui vous intéresse et je vous en présenterai "
                "le récapitulatif."
            )

        self.planner.create_plan(procedure_id)
        self.context.procedure_id = procedure_id
        self._answers = []
        self._checked_docs = set()
        if self.planner.is_complete():
            return self._handle_completion()
        return (
            "C'est parti ! Vous pouvez à tout moment écrire **modifier** pour corriger "
            "votre dernière réponse, **je ne sais pas** pour obtenir une explication, ou "
            "**passer** pour remettre une question à plus tard.\n\n"
            f"{self._resume_code_note()}\n\n"
            + self._question_text()
        )

    def _sync_steps_to_db(self):
        if not self.session_id:
            return
        for step in self.planner.plan:
            self.session_mgr.upsert_step_progress(
                self.session_id,
                step["id"],
                step["titre"],
                step["statut"].value,
            )

    # ------------------------------------------------------------------
    # Phase 3 — Collecte d'informations (procédure en cours)
    # ------------------------------------------------------------------

    def _handle_collection(
        self,
        message: str,
        finalize: bool = True,
        on_token: Callable[[str], None] | None = None,
    ) -> str:
        command = self._detect_command(message)
        if command == "undo":
            return self._undo_last_answer()
        if command == "unknown":
            return self._explain_current_question()
        if command != "skip" and self._is_side_question(message):
            return self._answer_side_question(message, on_token=on_token, include_current_question=True)

        if command == "skip":
            normalized_value = SKIPPED_VALUE
        else:
            missing_key = self.planner.missing_info()
            if missing_key:
                is_valid, err, normalized_value = validate_field(missing_key, message)
                if not is_valid:
                    self._last_decision = {
                        "handler": "validation",
                        "raison": f"Format invalide pour '{missing_key}'",
                        "rag_chunks": 0,
                    }
                    return f"⚠️ {err}\n\n{self._question_text()}"
            else:
                normalized_value = message

        missing_key  = self.planner.missing_info()
        current_step = self.planner.current_step()
        if missing_key:
            self.planner.record_info(missing_key, normalized_value)
            self.context.update_info(missing_key, normalized_value)
            self._answers.append({"step_id": current_step["id"], "key": missing_key})
            if self.session_id and current_step:
                self.session_mgr.save_collected_info(
                    self.session_id,
                    current_step["id"],
                    missing_key,
                    normalized_value,
                )

        if self.planner.is_complete():
            return self._handle_completion(on_token=on_token) if finalize else ""

        current_step = self.planner.current_step()
        remaining    = [k for k in current_step.get("infos_requises", [])
                        if k not in current_step.get("infos_collectees", {})]
        self._last_decision = {
            "handler": "collecte",
            "raison": f"Collecte en cours — étape {current_step['id']}: {current_step['titre']}",
            "rag_chunks": 0,
            "etape_courante": current_step,
            "champs_manquants": remaining,
            "infos_collectees": dict(self.context.collected_info),
            "plan_snapshot": self._plan_snapshot(),
        }
        return self._question_text()

    # ------------------------------------------------------------------
    # Phase 4 — Finalisation
    # ------------------------------------------------------------------

    def _handle_completion(self, on_token: Callable[[str], None] | None = None) -> str:
        proc       = self.planner.procedure
        total_fees = self.planner.get_total_fees()
        rag_context = self.rag.query(
            f"etapes documents frais {proc.get('titre', '')}",
            n_results=3,
            procedure_id=self.context.procedure_id,
        )
        rag_chunks = len(rag_context.split("---")) if rag_context else 0
        self._last_decision = {
            "handler": "finalisation",
            "raison": "Toutes les infos collectées — génération du résumé final",
            "rag_chunks": rag_chunks,
            "etape_courante": None,
            "champs_manquants": [],
            "infos_collectees": dict(self.context.collected_info),
            "plan_snapshot": self._plan_snapshot(),
        }
        system = (
            "Tu es MAA, assistant administratif marocain expert. "
            f"Toutes les informations ont été collectées pour : {proc.get('titre', '')}.\n"
            f"Résumé des infos : {self.context.get_collected_info()}.\n"
            f"Plan complet :\n{self.planner.plan_summary()}\n"
            f"Frais totaux estimés : {total_fees} MAD\n"
            f"Durée estimée : {proc.get('duree_est', '-')}\n"
            + (f"Documentation officielle :\n{rag_context}\n" if rag_context else "")
            + "INSTRUCTIONS : "
            "1) Une phrase de félicitation courte. "
            "2) Tableau ou liste courte des infos collectées (clé : valeur). "
            "3) Les prochaines étapes physiques avec les documents à apporter. "
            "4) Les frais exacts. "
            f"5) Si une information vaut « {SKIPPED_VALUE} », liste-la comme restant à fournir. "
            "Sois structuré et concis. Réponds en français."
        )
        response = self._chat(self.context.get_history_for_llm(), system, on_token=on_token)
        sources_suffix = f"\n\n---\n\n{self._sources_block(proc)}"
        if on_token is not None:
            on_token(sources_suffix)
        return f"{response}{sources_suffix}"

    # ------------------------------------------------------------------
    # Reset
    # ------------------------------------------------------------------

    def reset(self):
        self.end_session()
        self.planner             = Planner(kb_loader=self.kb_loader)
        self.context             = ContextManager()
        self.recommender         = Recommender()
        self._in_recommendation  = False
        self._pending_procedure  = None
        self._answers            = []
        self._checked_docs       = set()
        self.session_id          = None
        self._call_count         = 0
