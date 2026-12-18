"""Configuração lida do .env (nunca coloque chaves no código)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")


def obrigatoria(nome: str) -> str:
    valor = os.getenv(nome, "").strip()
    if not valor:
        raise SystemExit(f"Variável {nome} não definida no .env (veja .env.example).")
    return valor


GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MATERIAIS_DIR = Path(os.getenv("MATERIAIS_DIR", "").strip() or ".")
MODELO_EMBEDDING = os.getenv("MODELO_EMBEDDING", "gemini-embedding-001")
MODELO_LLM = os.getenv("MODELO_LLM", "gemini-3.5-flash-lite")
CHROMA_DIR = RAIZ / "data" / "chroma"
COLECAO = "curso"
