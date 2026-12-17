"""Divisão das aulas em trechos (chunks) para a busca do tutor.

Estratégia:
- Resumo: cada seção vira um chunk (já é um bloco de assunto coerente).
- Transcrição: juntamos trechos seguidos até ~TAMANHO_ALVO caracteres,
  repetindo o último trecho no chunk seguinte (sobreposição), para não
  cortar uma explicação no meio.

Cada chunk leva metadados (módulo, aula, horário) para a citação.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from tutor.ingest import Aula

TAMANHO_ALVO = 1500  # caracteres (~350-400 tokens em português)


@dataclass
class Chunk:
    id: str
    texto: str
    metadados: dict


def _id(*partes: object) -> str:
    return hashlib.sha1("|".join(map(str, partes)).encode()).hexdigest()[:16]


def _base(aula: Aula) -> dict:
    return {
        "modulo": aula.modulo,
        "aula": aula.numero,
        "titulo_aula": aula.titulo,
        "tema": aula.tema,
        "arquivo": aula.arquivo,
    }


def chunks_do_resumo(aula: Aula) -> list[Chunk]:
    chunks = []
    for i, secao in enumerate(aula.secoes):
        texto = f"Aula {aula.numero:02d}: {aula.titulo}\n{aula.tema}\n{secao.titulo}\n" + "\n".join(f"- {l}" for l in secao.linhas)
        meta = _base(aula) | {"tipo": "resumo", "secao": secao.titulo}
        chunks.append(Chunk(_id(aula.modulo, aula.numero, "resumo", i), texto, meta))
    return chunks


def inicio_fala(texto: str, palavras: int = 8) -> str:
    """Primeiras palavras do trecho: servem para achar o ponto com Ctrl+F."""
    return " ".join(texto.split()[:palavras])


def chunks_da_transcricao(aula: Aula, tamanho_alvo: int = TAMANHO_ALVO) -> list[Chunk]:
    chunks: list[Chunk] = []
    trechos = aula.transcricao
    i = 0
    while i < len(trechos):
        grupo = [trechos[i]]
        tamanho = len(trechos[i].texto)
        j = i + 1
        while j < len(trechos) and tamanho + len(trechos[j].texto) <= tamanho_alvo:
            grupo.append(trechos[j])
            tamanho += len(trechos[j].texto)
            j += 1

        texto = " ".join(t.texto for t in grupo)
        meta = _base(aula) | {
            "tipo": "transcricao",
            "horario_inicio": grupo[0].horario,
            "horario_fim": grupo[-1].horario,
            "minuto_inicio": grupo[0].minuto,
            "minuto_fim": grupo[-1].minuto,
            "inicio_fala": inicio_fala(grupo[0].texto),
        }
        chunks.append(Chunk(_id(aula.modulo, aula.numero, "transc", i), texto, meta))

        if j >= len(trechos):
            break
        # Sobreposição: o próximo chunk começa no último trecho deste,
        # a menos que o grupo tenha só 1 trecho (evita laço infinito).
        i = j - 1 if len(grupo) > 1 else j
    return chunks


def chunks_da_aula(aula: Aula) -> list[Chunk]:
    return chunks_do_resumo(aula) + chunks_da_transcricao(aula)


def citacao(meta: dict) -> str:
    """Fonte do chunk, ex.:
    'Aula 10, resumo: Testes e verificação'
    'Aula 10, ~min 4–5 (16:56–16:57): "o teste de criptografia verifica se..."'
    """
    base = f"Aula {meta['aula']:02d}"
    if meta["tipo"] == "resumo":
        return f"{base}, resumo: {meta['secao']}"
    mi, mf = meta["minuto_inicio"], meta["minuto_fim"]
    hi, hf = meta["horario_inicio"], meta["horario_fim"]
    minutos = f"~min {mi}" if mi == mf else f"~min {mi}–{mf}"
    horarios = hi if hi == hf else f"{hi}–{hf}"
    return f'{base}, {minutos} ({horarios}): "{meta["inicio_fala"]}..."'
