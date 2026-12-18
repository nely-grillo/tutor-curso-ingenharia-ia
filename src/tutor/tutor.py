"""Tutor RAG: busca os trechos mais parecidos com a pergunta e pede ao Gemini
uma resposta baseada só neles, citando as fontes numeradas.
"""

from __future__ import annotations

from tutor import gemini
from tutor.chunking import citacao
from tutor.indice import buscar

SISTEMA = """Você é um tutor do curso de Engenharia de IA. Responda em português.
Regras:
- Use SOMENTE as fontes fornecidas. Se elas não bastarem, diga claramente que o
  conteúdo das aulas indexadas não cobre a pergunta.
- Cite as fontes no texto com o número entre colchetes, ex.: [1], [2].
- Seja didático e objetivo. Inclua exemplos de código só se aparecerem nas fontes."""


def responder(pergunta: str, k: int = 6) -> tuple[str, list[dict]]:
    trechos = buscar(pergunta, k)
    contexto = "\n\n".join(
        f"[{n}] ({citacao(t['meta'])})\n{t['texto']}" for n, t in enumerate(trechos, 1)
    )
    prompt = f"Fontes:\n{contexto}\n\nPergunta: {pergunta}"
    return gemini.gerar(prompt, SISTEMA), trechos
