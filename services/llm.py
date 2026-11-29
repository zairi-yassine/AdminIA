# services/llm.py
# Ce fichier gère les appels au LLM (Ollama, Groq, OpenRouter ou OpenAI).
# Le provider est contrôlé par la variable d'environnement LLM_PROVIDER.

import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()  # charge le fichier .env


class LLMService:

    def __init__(self):
        provider = (os.getenv("LLM_PROVIDER") or "ollama").lower()

        if provider == "openai":
            self.client = OpenAI(
                api_key=os.getenv("OPENAI_API_KEY"),
            )
            self.model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        elif provider == "groq":
            self.client = OpenAI(
                api_key=os.getenv("GROQ_API_KEY"),
                base_url="https://api.groq.com/openai/v1",
            )
            self.model = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
        elif provider == "openrouter":
            self.client = OpenAI(
                api_key=os.getenv("OPENROUTER_API_KEY"),
                base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            )
            self.model = os.getenv("LLM_MODEL", "google/gemma-4-31b-it:free")
        else:  # ollama
            self.client = OpenAI(
                api_key=os.getenv("OLLAMA_API_KEY", "ollama"),
                base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"),
            )
            self.model = os.getenv("LLM_MODEL", "llama3.2")

    @staticmethod
    def _build_messages(messages: list, system_prompt: str = "") -> list:
        full_messages = []
        if system_prompt:
            full_messages.append({"role": "system", "content": system_prompt})
        full_messages.extend(messages)
        return full_messages

    def chat(
        self,
        messages: list,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        """Envoie une conversation au LLM et retourne sa réponse."""
        full_messages = self._build_messages(messages, system_prompt)
        response = self.client.chat.completions.create(
            model=self.model,
            messages=full_messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.choices[0].message.content or ""

    def chat_stream(
        self,
        messages: list,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ):
        """Streaming version — yields text chunks token by token."""
        full_messages = self._build_messages(messages, system_prompt)
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=full_messages,
            max_tokens=max_tokens,
            temperature=temperature,
            stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

    def change_model(self, model_name: str):
        """Permet de changer de modèle facilement."""
        self.model = model_name
        print(f"Modèle changé : {model_name}")
