from pathlib import Path

from tutor.chunking import citacao, chunks_da_transcricao
from tutor.ingest import calcular_minutos, Aula, TrechoTranscricao, RE_HORARIO, numero_da_aula, remover_sobreposicao


def test_horario_com_e_sem_hifen():
    assert RE_HORARIO.match("19:48 - Muito conteúdo").groups() == ("19:48", "Muito conteúdo")
    assert RE_HORARIO.match("17:30 Tools dentro").groups() == ("17:30", "Tools dentro")


def test_numero_da_aula():
    assert numero_da_aula(Path("01- Visão geral.docx")) == 1
    assert numero_da_aula(Path("MCP.docx")) is None
    assert numero_da_aula(Path("Indicações de leitura.docx")) is None


def test_remove_sobreposicao_da_transcricao():
    ant = "Muito conteúdo tratando a MCP. O dia, mas não foi isso. O que aconteceu foi mais simples."
    atu = "O dia, mas não foi isso. O que aconteceu foi mais simples. O mercado cansou."
    assert remover_sobreposicao(ant, atu) == "O mercado cansou."


def test_sem_sobreposicao_mantem_texto():
    assert remover_sobreposicao("abc def ghi", "texto novo sem repetição") == "texto novo sem repetição"


def test_chunks_transcricao_com_sobreposicao_e_citacao():
    aula = Aula("M3", 10, "T", "10-x.docx",
                transcricao=[TrechoTranscricao(f"16:{50+i}", "x" * 600) for i in range(5)])
    chunks = chunks_da_transcricao(aula, tamanho_alvo=1300)
    assert [c.metadados["horario_inicio"] for c in chunks] == ["16:50", "16:51", "16:52", "16:53"]
    calcular_minutos(aula.transcricao)
    chunks = chunks_da_transcricao(aula, tamanho_alvo=1300)
    assert citacao(chunks[0].metadados) == 'Aula 10, ~min 0–1 (16:50–16:51): "' + "x" * 600 + '..."'


def test_pausa_longa_conta_um_minuto():
    t = [TrechoTranscricao(h, "a") for h in ["20:10", "20:11", "20:25", "20:26", "20:28"]]
    assert calcular_minutos(t) == 1
    assert [x.minuto for x in t] == [0, 1, 2, 3, 5]


def test_virada_da_meia_noite():
    t = [TrechoTranscricao(h, "a") for h in ["23:59", "00:00"]]
    assert calcular_minutos(t) == 0
    assert t[1].minuto == 1
