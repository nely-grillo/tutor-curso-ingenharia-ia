from pathlib import Path

import pytest

from tutor import gemini, indice
from tutor.chunking import Chunk


class FalhaDeCota(Exception):
    pass


def test_progresso_fica_salvo_se_a_cota_acabar(tmp_path, monkeypatch):
    monkeypatch.setattr(indice.config, "CHROMA_DIR", tmp_path / "chroma")
    monkeypatch.setattr(gemini, "LOTE_EMBEDDING", 2)
    chunks = [Chunk(f"id{i}", f"texto {i}", {"modulo": "M", "aula": 1}) for i in range(5)]
    monkeypatch.setattr(indice, "ler_modulo", lambda p: [None])
    monkeypatch.setattr(indice, "chunks_da_aula", lambda a: chunks)

    chamadas = {"n": 0}

    def embeddings_falha_no_segundo_lote(textos, tipo):
        chamadas["n"] += 1
        if chamadas["n"] == 2:
            raise FalhaDeCota()
        return [[0.1, 0.2, 0.3] for _ in textos]

    monkeypatch.setattr(gemini, "embeddings", embeddings_falha_no_segundo_lote)
    with pytest.raises(FalhaDeCota):
        indice.indexar_modulo(Path("M"))
    assert len(indice.colecao().get(where={"modulo": "M"})["ids"]) == 2   # 1º lote salvo

    monkeypatch.setattr(gemini, "embeddings", lambda t, tipo: [[0.1, 0.2, 0.3] for _ in t])
    r = indice.indexar_modulo(Path("M"))
    assert r["indexados"] == 3 and r["inalterados"] == 2              # continua de onde parou
