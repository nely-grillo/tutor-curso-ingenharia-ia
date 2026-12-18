"""Índice vetorial no Chroma (arquivo local em data/chroma).

Indexação incremental: cada chunk guarda o hash do seu texto. Na próxima
execução, só geramos embeddings dos chunks novos ou alterados, e apagamos
os que deixaram de existir. Assim não gastamos cota do Gemini à toa.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import chromadb

from tutor import config, gemini
from tutor.chunking import Chunk, chunks_da_aula
from tutor.ingest import ler_modulo

log = logging.getLogger(__name__)


def colecao():
    config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    cliente = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
    # Passamos os vetores prontos (Gemini); Chroma só guarda e busca.
    # Distância por cosseno, a usual para embeddings de texto.
    return cliente.get_or_create_collection(
        config.COLECAO, embedding_function=None, metadata={"hnsw:space": "cosine"}
    )


def _hash(texto: str) -> str:
    return hashlib.sha1(texto.encode()).hexdigest()


def indexar_modulo(pasta: Path) -> dict:
    col = colecao()
    chunks: list[Chunk] = [c for a in ler_modulo(pasta) for c in chunks_da_aula(a)]
    modulo = pasta.name

    existentes = col.get(where={"modulo": modulo}, include=["metadatas"])
    hash_atual = {i: m.get("hash") for i, m in zip(existentes["ids"], existentes["metadatas"])}

    novos = [c for c in chunks if hash_atual.get(c.id) != _hash(c.texto)]
    ids_validos = {c.id for c in chunks}
    removidos = [i for i in hash_atual if i not in ids_validos]

    if removidos:
        col.delete(ids=removidos)
    # Grava lote a lote: se a cota acabar no meio, o que já foi processado
    # fica salvo e a próxima execução continua de onde parou.
    lote = gemini.LOTE_EMBEDDING
    for i in range(0, len(novos), lote):
        parte = novos[i : i + lote]
        vetores = gemini.embeddings([c.texto for c in parte], "RETRIEVAL_DOCUMENT")
        col.upsert(
            ids=[c.id for c in parte],
            documents=[c.texto for c in parte],
            embeddings=vetores,
            metadatas=[c.metadados | {"hash": _hash(c.texto)} for c in parte],
        )
        log.info("Indexados %d/%d trechos novos", min(i + lote, len(novos)), len(novos))
    resumo = {"modulo": modulo, "total": len(chunks), "indexados": len(novos),
              "inalterados": len(chunks) - len(novos), "removidos": len(removidos)}
    log.info("Indexação: %s", resumo)
    return resumo


def buscar(pergunta: str, k: int = 6) -> list[dict]:
    vetor = gemini.embeddings([pergunta], "RETRIEVAL_QUERY")[0]
    r = colecao().query(query_embeddings=[vetor], n_results=k,
                        include=["documents", "metadatas", "distances"])
    return [
        {"texto": d, "meta": m, "distancia": dist}
        for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])
    ]
