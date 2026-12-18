"""Chamadas ao Gemini (embeddings e geração) com retentativa em caso de limite.

O free tier tem limite de requisições por minuto: quando a API responde 429
(RESOURCE_EXHAUSTED), esperamos e tentamos de novo, com espera crescente.
"""

from __future__ import annotations

import logging
import time

from google import genai
from google.genai import errors, types

from tutor import config

log = logging.getLogger(__name__)
_cliente: genai.Client | None = None

LOTE_EMBEDDING = 50  # textos por requisição de embedding


def cliente() -> genai.Client:
    global _cliente
    if _cliente is None:
        _cliente = genai.Client(api_key=config.obrigatoria("GEMINI_API_KEY"))
    return _cliente


def _com_retentativa(func, tentativas: int = 6):
    espera = 10
    for n in range(1, tentativas + 1):
        try:
            return func()
        except errors.APIError as e:
            if e.code in (429, 500, 503) and n < tentativas:
                log.warning("Gemini respondeu %s; nova tentativa em %ss", e.code, espera)
                time.sleep(espera)
                espera = min(espera * 2, 120)
                continue
            raise


def embeddings(textos: list[str], tipo: str) -> list[list[float]]:
    """tipo: 'RETRIEVAL_DOCUMENT' para trechos, 'RETRIEVAL_QUERY' para perguntas.

    O modelo gera vetores diferentes para documento e pergunta, o que melhora
    a busca (recomendação da documentação do Gemini).
    """
    vetores: list[list[float]] = []
    for i in range(0, len(textos), LOTE_EMBEDDING):
        lote = textos[i : i + LOTE_EMBEDDING]
        resp = _com_retentativa(
            lambda: cliente().models.embed_content(
                model=config.MODELO_EMBEDDING,
                contents=lote,
                config=types.EmbedContentConfig(task_type=tipo),
            )
        )
        vetores.extend(e.values for e in resp.embeddings)
        log.info("Embeddings: %d/%d", len(vetores), len(textos))
    return vetores


def gerar(prompt: str, sistema: str) -> str:
    resp = _com_retentativa(
        lambda: cliente().models.generate_content(
            model=config.MODELO_LLM,
            contents=prompt,
            config=types.GenerateContentConfig(system_instruction=sistema, temperature=0.2),
        )
    )
    return resp.text or ""


def gerar_json(prompt: str, sistema: str, schema):
    """Saída estruturada: o Gemini devolve JSON validado contra um modelo Pydantic."""
    resp = _com_retentativa(
        lambda: cliente().models.generate_content(
            model=config.MODELO_LLM,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sistema,
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
    )
    return schema.model_validate_json(resp.text)
