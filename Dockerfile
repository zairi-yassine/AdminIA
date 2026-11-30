FROM python:3.12-slim

# Créer un utilisateur non-root (sécurité recommandée par HF)
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

WORKDIR $HOME/app

# Copier les fichiers de dépendances en premier (pour le cache Docker)
COPY --chown=user pyproject.toml uv.lock ./
# Installer uv et les dépendances
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev

# Copier le reste du projet
COPY --chown=user . .

# Exposer le port exigé par Hugging Face Spaces
EXPOSE 7860

# Lancer Chainlit sur le bon port
CMD ["uv", "run", "chainlit", "run", "chainlit_app.py", "--host", "0.0.0.0", "--port", "7860"]