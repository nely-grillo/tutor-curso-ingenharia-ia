from datetime import date, timedelta

from tutor import flashcards as fc

DIA0 = date(2027, 1, 1)


def _con(tmp_path, n=1):
    con = fc.conectar(tmp_path / "r.db")
    for i in range(n):
        con.execute("INSERT INTO cartoes (id, modulo, aula, tipo, frente, verso, fonte) "
                    "VALUES (?, 'M', 1, 'conceito', 'f', 'v', 'Aula 01')", (f"c{i}",))
    return con


def test_revisoes_nos_dias_1_3_7_21_e_aprendido(tmp_path):
    con = _con(tmp_path)
    dia = DIA0
    datas = []
    for _ in range(5):
        assert [c.id for c in fc.pendentes(con, dia)] == ["c0"]
        fc.responder(con, "c0", True, dia)
        prox = con.execute("SELECT proxima FROM cartoes").fetchone()[0]
        if prox is None:
            break
        dia = date.fromisoformat(prox)
        datas.append((dia - DIA0).days)
    assert datas == [1, 3, 7, 21]
    assert con.execute("SELECT aprendido FROM cartoes").fetchone()[0] == 1
    assert fc.pendentes(con, DIA0 + timedelta(days=60)) == []


def test_errar_volta_para_o_inicio(tmp_path):
    con = _con(tmp_path)
    fc.responder(con, "c0", True, DIA0)
    fc.responder(con, "c0", True, DIA0 + timedelta(days=1))
    fc.responder(con, "c0", False, DIA0 + timedelta(days=3))
    etapa, prox = con.execute("SELECT etapa, proxima FROM cartoes").fetchone()
    assert etapa == 0 and prox == (DIA0 + timedelta(days=4)).isoformat()


def test_limite_de_novos_por_dia(tmp_path):
    con = _con(tmp_path, n=fc.NOVOS_POR_DIA + 5)
    assert len(fc.pendentes(con, DIA0)) == fc.NOVOS_POR_DIA
    for c in fc.pendentes(con, DIA0)[:3]:
        fc.responder(con, c.id, True, DIA0)
    assert len(fc.pendentes(con, DIA0)) == fc.NOVOS_POR_DIA - 3   # mesmo dia: não repõe
    assert len(fc.pendentes(con, DIA0 + timedelta(days=1))) == fc.NOVOS_POR_DIA + 3  # 3 revisões + 15 novos


def test_cartoes_da_extracao():
    ext = {"conceitos": [{"nome": "MCP", "definicao": "d", "por_que_importa": "p", "fonte": "~min 3"}],
           "glossario": [{"termo": "Zod", "definicao": "schemas"}]}
    cs = fc.cartoes_da_extracao("M", 10, ext)
    assert [c.frente for c in cs] == ["O que é **MCP**?", "Defina: **Zod**"]
    assert cs[0].fonte == "Aula 10 ~min 3"
