from __future__ import annotations

import asyncio
import logging
from pathlib import Path
import re
import unicodedata
import uuid

import chainlit as cl

from agent.core import AgentCore
from data.db import init_db
from services.kb_loader import KBLoader
from services.llm import LLMService
from services.pdf_reader import chunk_text, extract_text
from services.rag import RAGService
from services.session_manager import SessionManager
from tools.doc_gen import PDFGenerator

logger = logging.getLogger("maa")

# ── Init DB & shared read-only / client singletons once ──
init_db()
_SHARED_KB_LOADER: KBLoader | None = None
_SHARED_RAG: RAGService | None = None
_SHARED_LLM: LLMService | None = None
_SHARED_SESSION_MGR: SessionManager | None = None


def _get_shared_services() -> dict:
    global _SHARED_KB_LOADER, _SHARED_RAG, _SHARED_LLM, _SHARED_SESSION_MGR
    if _SHARED_KB_LOADER is None:
        _SHARED_KB_LOADER = KBLoader()
    if _SHARED_LLM is None:
        _SHARED_LLM = LLMService()
    if _SHARED_SESSION_MGR is None:
        _SHARED_SESSION_MGR = SessionManager()
    if _SHARED_RAG is None:
        _SHARED_RAG = RAGService()
        try:
            _SHARED_RAG.index_kb(_SHARED_KB_LOADER)
        except Exception:
            logger.exception("Échec de l'indexation RAG au démarrage")
    return {
        "kb_loader": _SHARED_KB_LOADER,
        "llm": _SHARED_LLM,
        "rag": _SHARED_RAG,
        "session_mgr": _SHARED_SESSION_MGR,
    }


def _create_agent() -> AgentCore:
    return AgentCore(**_get_shared_services())


_DELETE_COMMANDS = {"supprimer mes donnees", "effacer mes donnees"}
_GENERIC_ERROR = (
    "❌ Une erreur est survenue et votre message n'a pas pu être traité. "
    "Réessayez dans un instant."
)


# ─────────────────────────────────────────────────────────────────────
# 1. STARTERS
# ─────────────────────────────────────────────────────────────────────
@cl.set_starters
async def set_starters():
    return [
        cl.Starter(label="Choisir mon statut",    message="Je veux lancer une entreprise, quel statut juridique choisir ?"),
        cl.Starter(label="Créer une SARL AU",     message="Je veux créer une SARL à associé unique"),
        cl.Starter(label="Auto-Entrepreneur",     message="Je veux devenir auto-entrepreneur"),
        cl.Starter(label="Immatriculation CNSS",  message="Je veux m'immatriculer à la CNSS en tant qu'employeur"),
    ]


# ─────────────────────────────────────────────────────────────────────
# 2. HELPERS
# ─────────────────────────────────────────────────────────────────────
def _agent() -> AgentCore | None:
    return cl.user_session.get("agent")


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text)).strip()


def _in_progress(agent: AgentCore) -> bool:
    """True when abandoning the session would lose an unfinished procedure."""
    return bool(
        agent._in_recommendation
        or agent._pending_procedure
        or (agent.planner.plan and not agent.planner.is_complete())
    )


def _build_tracker_props(agent: AgentCore) -> dict:
    proc = agent.planner.procedure or {}
    plan = agent.planner.plan or []
    current_step = agent.planner.current_step()

    steps_data = []
    done_count = 0
    for s in plan:
        statut = s["statut"].value if hasattr(s["statut"], "value") else str(s["statut"])
        if statut == "done":
            done_count += 1
        steps_data.append({
            "id": s["id"],
            "titre": s["titre"],
            "statut": statut,
            "organisme": s.get("organisme", ""),
            "description": s.get("description", ""),
            "docs_requis": s.get("docs_requis", []),
            "frais": s.get("frais", 0),
            "delai": s.get("delai", ""),
            "lien_officiel": s.get("lien_officiel", ""),
        })

    procedure_sources = agent.kb_loader.get_sources(proc)
    step_organism = (current_step or {}).get("organisme", "")
    step_sources = (
        agent.kb_loader.get_sources({"etapes": [current_step]})
        if current_step else []
    )
    current_step_data = None
    if current_step:
        current_step_data = {
            "id": current_step["id"],
            "title": current_step["titre"],
            "description": current_step.get("description", ""),
            "organism": step_organism if step_organism not in ("", "—") else "",
            "documents": current_step.get("docs_requis", []),
            "fee": current_step.get("frais"),
            "delay": current_step.get("delai", ""),
            "sources": step_sources,
        }

    upcoming_documents = [
        {
            "stepId": step["id"],
            "stepTitle": step["titre"],
            "documents": step.get("docs_requis", []),
        }
        for step in plan
        if step["statut"].value == "pending" and step.get("docs_requis")
    ]
    all_documents = [
        {
            "stepId": step["id"],
            "stepTitle": step["titre"],
            "documents": step.get("docs_requis", []),
        }
        for step in plan
        if step.get("docs_requis")
    ]
    estimated_fees = proc.get("frais_est", {})
    checked_docs = sorted(getattr(agent, "_checked_docs", set()))
    collected_info = dict(getattr(getattr(agent, "context", None), "collected_info", {}))
    return {
        "procedureTitle": proc.get("titre", "Procédure administrative"),
        "steps": steps_data,
        "currentStep": current_step_data,
        "upcomingDocuments": upcoming_documents,
        "allDocuments": all_documents,
        "collectedInfo": collected_info,
        "checkedDocs": checked_docs,
        "doneCount": done_count,
        "totalCount": len(plan),
        "progress": round(agent.planner.progress() * 100),
        "isComplete": agent.planner.is_complete(),
        "organizations": proc.get("organisme", []),
        "duration": proc.get("duree_est", ""),
        "estimatedFees": estimated_fees,
        "sources": procedure_sources,
        "lastVerified": proc.get("derniere_verification") or "",
        "resumeCode": agent.session_id or "",
    }


async def _refresh_sidebar(agent: AgentCore):
    """Update or hide the sidebar using ElementSidebar static methods."""
    if not agent.planner.plan:
        await cl.ElementSidebar.set_elements([])
        return

    tracker = cl.CustomElement(
        name="ProcedureTracker",
        props=_build_tracker_props(agent),
        display="inline",
    )

    await cl.ElementSidebar.set_title("📋 Suivi de procédure")
    await cl.ElementSidebar.set_elements([tracker])


def _get_step_label(agent: AgentCore) -> str:
    if not agent.planner.plan and not agent._in_recommendation and not agent._pending_procedure:
        return "🔍 Identification de la démarche"
    if agent._in_recommendation:
        return "📋 Analyse du profil"
    if agent._pending_procedure:
        return "✅ Confirmation de la démarche"
    if agent.planner.plan and not agent.planner.is_complete():
        step = agent.planner.current_step()
        if step:
            return f"📝 Mise à jour des informations — étape {step['id']}/{len(agent.planner.plan)}"
    return "🎯 Préparation du résumé"


def _build_quick_actions(agent: AgentCore) -> list[cl.Action]:
    actions: list[cl.Action] = []
    if agent._pending_procedure:
        actions.extend([
            cl.Action(name="quick_reply", label="Démarrer cette démarche", icon="check",
                      payload={"text": "Oui, je confirme"}),
            cl.Action(name="quick_reply", label="Autre démarche", icon="x",
                      payload={"text": "Non, je cherche une autre démarche"}),
        ])
    elif agent.planner.plan and not agent.planner.is_complete():
        if agent._answers:
            actions.append(cl.Action(name="quick_reply", label="Modifier ma réponse",
                                     icon="undo-2", payload={"text": "Modifier ma réponse"}))
        actions.extend([
            cl.Action(name="quick_reply", label="Je ne sais pas", icon="circle-help",
                      payload={"text": "Je ne sais pas"}),
            cl.Action(name="quick_reply", label="Passer cette question", icon="skip-forward",
                      payload={"text": "Passer cette question"}),
        ])
    elif agent.planner.is_complete():
        if agent._answers:
            actions.append(cl.Action(name="quick_reply", label="Modifier ma réponse",
                                     icon="undo-2", payload={"text": "Modifier ma réponse"}))
        actions.extend([
            cl.Action(name="reset_session", label="Nouvelle démarche",
                      icon="rotate-ccw", payload={}),
            cl.Action(name="delete_data", label="Supprimer mes données",
                      icon="trash-2", payload={}),
        ])
    return actions


async def _clear_previous_actions():
    """Buttons of an older message must not act on the current question."""
    previous = cl.user_session.get("last_message")
    if previous:
        await previous.remove_actions()
        cl.user_session.set("last_message", None)


async def _send_with_actions(content: str, actions: list[cl.Action]):
    await _clear_previous_actions()
    message = cl.Message(content=content, actions=actions)
    await message.send()
    cl.user_session.set("last_message", message)


async def _ingest_uploaded_pdfs(agent: AgentCore, elements: list | None) -> int:
    """Extract and index any attached PDF files into RAG."""
    if not elements:
        return 0
    total_chunks = 0
    for el in elements:
        name = getattr(el, "name", "") or ""
        mime = getattr(el, "mime", "") or ""
        path = getattr(el, "path", None)
        if not path:
            continue
        if "pdf" not in mime.lower() and not name.lower().endswith(".pdf"):
            continue
        try:
            pdf_bytes = await asyncio.to_thread(Path(path).read_bytes)
            text = await asyncio.to_thread(extract_text, pdf_bytes)
            chunks = chunk_text(text)
            if chunks:
                doc_id = uuid.uuid4().hex[:8]
                total_chunks += await asyncio.to_thread(
                    agent.rag.index_document, doc_id, chunks, name
                )
        except Exception:
            logger.exception("Échec d'indexation du PDF %s", name)
    return total_chunks


async def _build_pdf_element(agent: AgentCore) -> cl.Pdf:
    pdf_bytes = await asyncio.to_thread(
        PDFGenerator().generate_summary,
        agent.planner.procedure,
        agent.context.collected_info,
        agent.planner.plan,
        agent.session_id or "",
    )
    return cl.Pdf(name="plan_action.pdf", content=pdf_bytes, display="inline")


async def _process_turn(text: str):
    agent = _agent()
    if not agent:
        agent = await asyncio.to_thread(_create_agent)
        cl.user_session.set("agent", agent)

    await _clear_previous_actions()
    step_label = _get_step_label(agent)

    loop = asyncio.get_running_loop()
    token_queue: asyncio.Queue[str | None] = asyncio.Queue()

    def on_token(tok: str):
        loop.call_soon_threadsafe(token_queue.put_nowait, tok)

    msg_out = cl.Message(content="")
    await msg_out.send()
    streamed_any = False

    async def _run_agent() -> str:
        try:
            return await asyncio.to_thread(agent.respond, text, on_token)
        finally:
            loop.call_soon_threadsafe(token_queue.put_nowait, None)

    try:
        async with cl.Step(name=step_label, type="tool", show_input=False) as step:
            agent_task = asyncio.create_task(_run_agent())
            while True:
                tok = await token_queue.get()
                if tok is None:
                    break
                streamed_any = True
                await msg_out.stream_token(tok)
            response = await agent_task
            step.output = agent._last_decision.get("raison", "Réponse prête.")
    except Exception:
        logger.exception("Échec du traitement du message")
        msg_out.content = _GENERIC_ERROR
        await msg_out.update()
        return

    await _refresh_sidebar(agent)

    elements: list[cl.Element] = []
    if agent.planner.is_complete():
        try:
            elements.append(await _build_pdf_element(agent))
        except Exception:
            logger.exception("Échec de la génération du PDF")
            await cl.Message(
                content="⚠️ Le résumé PDF n'a pas pu être généré. Le plan reste disponible ci-dessous."
            ).send()

    actions = _build_quick_actions(agent)
    if not streamed_any:
        msg_out.content = response
    msg_out.elements = elements
    msg_out.actions = actions
    await msg_out.update()
    cl.user_session.set("last_message", msg_out)


async def _start_new_session(message: str, delete: bool = False):
    agent = _agent()
    if agent:
        await asyncio.to_thread(agent.delete_session_data if delete else agent.reset)
    else:
        cl.user_session.set("agent", await asyncio.to_thread(_create_agent))

    await _clear_previous_actions()
    await cl.ElementSidebar.set_elements([])
    await cl.Message(content=message).send()


async def _ask_delete_confirmation():
    await _send_with_actions(
        "🗑️ **Supprimer vos données ?** Les messages, les informations fournies, l'état "
        "et la progression de cette session seront supprimés de la base de l'application. "
        "L'historique déjà affiché dans cette conversation et les éventuelles copies "
        "techniques du fournisseur de modèle ne sont pas effacés. Le code de reprise ne "
        "fonctionnera plus.",
        [
            cl.Action(name="confirm_delete", label="Oui, tout supprimer", icon="trash-2", payload={}),
            cl.Action(name="cancel_action", label="Annuler", icon="x", payload={}),
        ],
    )


# ─────────────────────────────────────────────────────────────────────
# 3. LIFECYCLE & ACTIONS
# ─────────────────────────────────────────────────────────────────────
@cl.on_chat_start
async def on_chat_start():
    agent = await asyncio.to_thread(_create_agent)
    cl.user_session.set("agent", agent)
    await cl.ElementSidebar.set_elements([])


@cl.on_chat_end
async def on_chat_end():
    agent = _agent()
    if agent:
        await asyncio.to_thread(agent.end_session)


@cl.on_message
async def on_message(msg: cl.Message):
    agent = _agent()
    if not agent:
        agent = await asyncio.to_thread(_create_agent)
        cl.user_session.set("agent", agent)

    indexed_chunks = await _ingest_uploaded_pdfs(agent, getattr(msg, "elements", None))
    text = msg.content.strip()
    if not text:
        if indexed_chunks > 0:
            await cl.Message(
                content=f"📄 Document PDF analysé ({indexed_chunks} extraits indexés). Posez votre question ou décrivez votre démarche."
            ).send()
        return
    if _normalize(text) in _DELETE_COMMANDS:
        await _ask_delete_confirmation()
        return
    if indexed_chunks > 0:
        await cl.Message(
            content=f"📄 Document PDF pris en compte ({indexed_chunks} extraits indexés)."
        ).send()
    await _process_turn(text)


@cl.action_callback("toggle_doc")
async def on_toggle_doc(action: cl.Action):
    agent = _agent()
    doc = (action.payload or {}).get("doc", "")
    if agent and doc:
        await asyncio.to_thread(agent.toggle_doc, doc)
        await _refresh_sidebar(agent)


@cl.action_callback("export_pdf")
async def on_export_pdf(action: cl.Action):
    agent = _agent()
    if not agent or not agent.planner.plan:
        await cl.Message(
            content="ℹ️ Démarrez d'abord une démarche pour générer son plan PDF."
        ).send()
        return
    try:
        pdf_el = await _build_pdf_element(agent)
    except Exception:
        logger.exception("Échec de l'export PDF à la demande")
        await cl.Message(
            content="⚠️ Le résumé PDF n'a pas pu être généré pour le moment."
        ).send()
        return

    pct = round(agent.planner.progress() * 100)
    status_note = (
        "Voici votre plan d'action PDF complet :"
        if agent.planner.is_complete()
        else f"Voici l'aperçu PDF de votre démarche à ce stade ({pct} %) :"
    )
    await cl.Message(content=f"📄 {status_note}", elements=[pdf_el]).send()


@cl.action_callback("quick_reply")
async def on_quick_reply(action: cl.Action):
    reply_text = (action.payload or {}).get("text", "").strip()
    if not reply_text:
        return
    await cl.Message(content=reply_text, author="User", type="user_message").send()
    await _process_turn(reply_text)


@cl.action_callback("reset_session")
async def on_reset_session(action: cl.Action):
    agent = _agent()
    if agent and _in_progress(agent):
        await _send_with_actions(
            "⚠️ **Abandonner la démarche en cours ?** Elle sera fermée et une nouvelle "
            "session démarrera. Si vous avez noté son code de reprise, vous pourrez la "
            "retrouver plus tard.",
            [
                cl.Action(name="confirm_reset", label="Oui, recommencer", icon="rotate-ccw", payload={}),
                cl.Action(name="cancel_action", label="Continuer ma démarche", icon="x", payload={}),
            ],
        )
        return
    await on_confirm_reset(action)


@cl.action_callback("confirm_reset")
async def on_confirm_reset(action: cl.Action):
    await _start_new_session(
        "🔄 **Nouvelle session démarrée.** Décrivez votre prochaine démarche administrative."
    )


@cl.action_callback("delete_data")
async def on_delete_data(action: cl.Action):
    await _ask_delete_confirmation()


@cl.action_callback("confirm_delete")
async def on_confirm_delete(action: cl.Action):
    await _start_new_session(
        "🗑️ **Vos données ont été supprimées.** Décrivez une démarche pour repartir de zéro.",
        delete=True,
    )


@cl.action_callback("cancel_action")
async def on_cancel_action(action: cl.Action):
    await _clear_previous_actions()
    agent = _agent()
    question = agent._question_text() if agent else ""
    content = "D'accord, rien n'a été modifié."
    if question:
        content += f"\n\n{question}"
    await _send_with_actions(content, _build_quick_actions(agent) if agent else [])
