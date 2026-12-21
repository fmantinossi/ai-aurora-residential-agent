"""Caminhos e configuração central."""

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")
# API do Google AI Studio (não Vertex), sem depender de variável no .env.
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "FALSE")

DADOS = RAIZ / "dados"
ESTADO = RAIZ / "estado"
ESTADO.mkdir(exist_ok=True)

# Dados vivos do condomínio (reservas e visitantes) e sessões do ADK.
DB_CONDOMINIO = ESTADO / "condominio.db"
DB_SESSOES = ESTADO / "sessoes.db"

MODELO = os.environ.get("AURORA_MODEL") or "gemini-3.5-flash-lite"
APP_NAME = "aurora"
