---
title: MAA Admin Agent
emoji: 🇲🇦
colorFrom: green
colorTo: red
sdk: docker
app_port: 7860
pinned: false
---
<div align="center">
  <img src="assets/logo.png" alt="MAA Logo" width="120" />
  <h1>MAA — Morocco Administrative Agent</h1>
  <p><strong>L'agent IA conversationnel qui guide les citoyens marocains dans leurs démarches administratives.</strong></p>

  [![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)]()
  [![Chainlit](https://img.shields.io/badge/Chainlit-v2-red)]()
  [![React](https://img.shields.io/badge/React-Custom_UI-blue?logo=react)]()
  [![OpenAI](https://img.shields.io/badge/LLM-OpenAI_|_Groq_|_Ollama-brightgreen)]()
  [![Tests](https://img.shields.io/badge/Tests-95_passed-success)]()
</div>

---

## 🎯 Le Problème & La Solution

**Le constat :** Les démarches administratives au Maroc (création de SARL, CNSS, OMPIC, DGI) sont complexes, dispersées et génèrent beaucoup d'incertitude pour les citoyens et entrepreneurs.

**La solution :** **MAA** est un assistant intelligent qui ne se contente pas de répondre à des questions. Il **orchestre un plan d'action complet**. Il pose les bonnes questions, vérifie les documents requis, et génère un plan d'action PDF personnalisé. 

> **Ce qui rend MAA unique :** Il tourne en local (ou avec OpenAI/Groq), affiche son raisonnement en temps réel (ReAct), et possède une interface sur-mesure qui montre à l'utilisateur exactement où il en est dans sa démarche.

---

## 🎥 Démo Interactive

![MAA Demo](assets/screenshot.png)
*L'interface affiche le chat, la timeline de progression, et les documents à préparer en temps réel.*

---

## 🏗️ Architecture du Système

L'application est découpée en 3 couches distinctes pour garantir la maintenabilité et la testabilité.

![MAA Architecture](assets/architecture.png)

- **UI (Chainlit) :** Gère le chat, le streaming des réponses, et intègre un composant **React custom** (`ProcedureTracker.jsx`) pour la barre latérale.
- **Moteur Métier (AgentCore) :** Une machine à états à 5 phases (Routage ➔ Recommandation ➔ Confirmation ➔ Collecte ➔ Finalisation). Il utilise **ChromaDB** pour le RAG (Retrieval-Augmented Generation) et **SQLite** pour la persistance des sessions.
- **LLM Provider :** Entièrement découplé. Le même code fonctionne avec **OpenAI**, **Groq**, ou **Ollama** (100% local) via une simple variable d'environnement.

### Workflow de complétion d'une procédure
![MAA Workflow](assets/workflow.png)
*Le cycle de vie complet d'une demande utilisateur, de l'intention jusqu'à la génération du PDF.*

---

## 💡 Fonctionnalités Clés

- 🧠 **Raisonnement visible (ReAct) :** L'utilisateur voit les étapes de réflexion de l'IA dans le chat.
- 📚 **RAG ancré sur des données :** 5 procédures JSON (27 documents) indexés dans ChromaDB. L'IA ne devine pas, elle cite ses sources.
- 🌍 **LLM-Agnostique :** OpenAI (`gpt-4o-mini`) pour la vitesse, Groq pour le gratuit, Ollama pour le 100% hors-ligne.
- 📄 **Export PDF :** Génération d'un plan d'action personnalisé avec les étapes, les frais et les documents.
- 💾 **Persistance des sessions :** Reprise d'une conversation grâce à un code de session stocké dans SQLite.
- 🎨 **UI Custom :** Un tableau de bord React qui montre la progression et les documents à préparer.

---

## 🚀 Lancer le projet en local

### 1. Prérequis
- **Python 3.12+**
- **uv** (gestionnaire de paquets ultra-rapide) : `pip install uv`

### 2. Installation
```bash
git clone https://github.com/zairi-yassine/AdminIA.git
cd AdminIA
uv sync
