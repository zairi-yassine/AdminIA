# 🇲🇦 MAA — Morocco Administrative Agent

> **Assistant conversationnel guidé pour les démarches administratives marocaines
> (Auto-Entrepreneur, SARL AU, SARL, CNSS, OMPIC, DGI, Registre de Commerce) —
> Machine à états déterministe, RAG ChromaDB, suivi interactif React et export PDF.**

**Stack :** Chainlit · Python 3.12 · OpenAI / Groq / OpenRouter / Ollama · ChromaDB · SQLite (WAL) · MLflow · fpdf2

---

## Points clés de l'architecture

1. **Parcours guidé en 5 phases (`agent/core.py`, `agent/planner.py`) :**
   Routage hybride (mots-clés + repli LLM) → Recommandation de statut juridique → Confirmation → Collecte validée champ par champ (avec questions annexes sourcées par RAG) → Synthèse finale + PDF.
2. **Base de connaissances structurée et RAG (`data/kb/`, `services/rag.py`) :**
   7 procédures officielles indexées automatiquement dans ChromaDB avec détection de changement par empreinte SHA-256, plus indexation de PDF déposés par l'utilisateur (`services/pdf_reader.py`).
3. **LLM-agnostique (`services/llm.py`) :**
   Compatible OpenAI, Groq, OpenRouter et Ollama (local/hors-ligne) via `LLM_PROVIDER` et `LLM_MODEL`, avec streaming temps réel dans Chainlit.
4. **Sidebar React interactive (`public/elements/ProcedureTracker.jsx`) :**
   Suivi d'avancement en direct, checklist de pièces persistée, liens officiels et code de reprise de session (`reprendre <uuid>`).
5. **Observabilité & confidentialité (`services/mlflow_tracker.py`, `services/session_manager.py`) :**
   Runs MLflow isolés par session via `MlflowClient`, persistance SQLite en mode WAL et suppression complète des données à la demande (`supprimer mes données`).

---

## Architecture

```text
chainlit_app.py (UI Chainlit + streaming + PDF upload + sidebar)
   ├── public/elements/ProcedureTracker.jsx (React sidebar)
   └── agent/core.py (AgentCore : route → recommend → confirm → collect → complete)
         ├── agent/planner.py (Plan, StepStatus, progression, undo)
         ├── agent/validators.py (CIN, montants MAD, dates, énumérations)
         ├── services/kb_loader.py (7 procédures JSON + empreinte SHA-256)
         ├── services/recommender.py (Arbre de décision juridique)
         ├── services/rag.py (ChromaDB PersistentClient + uploads PDF)
         ├── services/llm.py (OpenAI / Groq / OpenRouter / Ollama)
         ├── services/session_manager.py + data/db.py (SQLite WAL)
         └── services/mlflow_tracker.py (MlflowClient isolé par session)
```

---

## Démarrage rapide

```bash
# 1. Installer les dépendances (avec uv)
uv sync --all-groups

# 2. Configurer l'environnement
cp .env.example .env
# Renseigner LLM_PROVIDER (ollama | groq | openrouter | openai) et la clé API si nécessaire

# 3. Lancer l'interface Chainlit
uv run chainlit run chainlit_app.py -w
```

---

## Tests

```bash
uv run pytest -v
```

| Fichier | Couverture |
|---|---|
| `tests/test_agent_phases.py` | Phases de l'agent, routage hybride LLM, questions annexes RAG, validation, undo/skip/reprise |
| `tests/test_kb_and_recommender.py` | Chargement des 7 procédures KB, détection d'intention, empreinte KB, arbre de décision |
| `tests/test_validators.py` | Validation CIN, capitaux, dates, entiers et régimes |
| `tests/test_planner_completion.py` | Progression du planificateur et étapes sans champs requis |
| `tests/test_rag_and_mlflow.py` | Ré-indexation auto RAG, uploads PDF et isolation concurrente MLflow |
| `tests/test_session_data_lifecycle.py` | Persistance SQLite, réouverture d'étape et suppression de session |
| `tests/test_pdf_generation.py` | Génération PDF `fpdf2` et compatibilité `cl.Pdf` |
| `tests/test_tracker_props.py` | Props de la sidebar `ProcedureTracker` |

---

## Structure du projet

```text
MAA/
├── chainlit_app.py                  # Point d'entrée Chainlit
├── chainlit.md                      # Écran d'accueil & confidentialité
├── agent/
│   ├── core.py                      # Machine à états & orchestration RAG/LLM
│   ├── planner.py                   # Gestion des étapes et progression
│   ├── context.py                   # Historique et informations collectées
│   └── validators.py                # Validation et normalisation des champs
├── services/
│   ├── kb_loader.py                 # Chargement KB JSON & routage mots-clés
│   ├── recommender.py               # Recommandation de statut juridique
│   ├── rag.py                       # Vectorisation & recherche ChromaDB
│   ├── pdf_reader.py                # Extraction et découpage PDF
│   ├── llm.py                       # Client LLM multi-fournisseurs + streaming
│   ├── session_manager.py           # CRUD sessions SQLite
│   └── mlflow_tracker.py            # Suivi MLflow isolé par session
├── tools/
│   └── doc_gen.py                   # Génération du plan d'action PDF
├── data/
│   ├── db.py                        # Schéma SQLite (WAL + FK cascade)
│   └── kb/                          # 7 fiches procédures (JSON)
├── public/
│   ├── elements/ProcedureTracker.jsx
│   └── stylesheet.css
└── tests/                           # 20 tests automatisés
```

---

## Licence

Projet académique — EMSI Casablanca 2026. © Yassine Zairi
