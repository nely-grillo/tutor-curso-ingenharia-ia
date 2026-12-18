"""Flashcards com revisão espaçada.

De onde vêm os cartões: das extrações por aula já salvas pelo `resumir`
(data/extracoes/). Conceitos e termos do glossário viram pergunta/resposta.
Não há chamada à IA aqui: custo zero de cota.

Agenda: revisões em 1, 3, 7 e 21 dias contados do primeiro estudo.
Entre uma revisão e a seguinte, os intervalos são 1, 2, 4 e 14 dias.
- "Lembrei": o cartão avança uma etapa.
- "Não lembrei": volta ao começo e reaparece amanhã.
Depois da revisão do dia 21 acertada, o cartão é dado como aprendido.

Tudo fica em um SQLite local (data/revisao.db), sem servidor.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from tutor import config

DB = config.RAIZ / "data" / "revisao.db"
DIR_EXTRACOES = config.RAIZ / "data" / "extracoes"

DIAS_DESDE_INICIO = [1, 3, 7, 21]
# Intervalo até a próxima revisão depois de acertar a etapa N
INTERVALOS = [b - a for a, b in zip([0] + DIAS_DESDE_INICIO, DIAS_DESDE_INICIO)]  # [1, 2, 4, 14]
NOVOS_POR_DIA = 15  # para não acumular dezenas de cartões no primeiro dia


@dataclass
class Cartao:
    id: str
    modulo: str
    aula: int
    tipo: str
    frente: str
    verso: str
    fonte: str
    etapa: int = 0
    proxima: str | None = None


def conectar(caminho=DB) -> sqlite3.Connection:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    con.executescript(
        """CREATE TABLE IF NOT EXISTS cartoes (
            id TEXT PRIMARY KEY, modulo TEXT, aula INTEGER, tipo TEXT,
            frente TEXT, verso TEXT, fonte TEXT,
            etapa INTEGER NOT NULL DEFAULT 0,  -- revisões acertadas em sequência
            proxima TEXT,                      -- data ISO; NULL = nunca estudado
            iniciado TEXT,                     -- dia do primeiro estudo
            aprendido INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS historico (
            cartao TEXT, dia TEXT, lembrou INTEGER, etapa_antes INTEGER
        );"""
    )
    return con


def _id(*partes: object) -> str:
    return hashlib.sha1("|".join(map(str, partes)).encode()).hexdigest()[:16]


def cartoes_da_extracao(modulo: str, aula: int, ext: dict) -> list[Cartao]:
    cartoes = []
    for c in ext.get("conceitos", []):
        verso = f"{c['definicao']}\n\nPor que importa: {c['por_que_importa']}"
        cartoes.append(Cartao(_id(modulo, aula, "conceito", c["nome"].lower()), modulo, aula,
                              "conceito", f"O que é **{c['nome']}**?", verso,
                              f"Aula {aula:02d} {c['fonte']}"))
    for t in ext.get("glossario", []):
        cartoes.append(Cartao(_id(modulo, aula, "termo", t["termo"].lower()), modulo, aula,
                              "termo", f"Defina: **{t['termo']}**", t["definicao"],
                              f"Aula {aula:02d}"))
    return cartoes


def sincronizar(con: sqlite3.Connection) -> dict:
    """Cria cartões novos a partir das extrações e atualiza o texto dos que
    mudaram, sem mexer no progresso de revisão."""
    novos = atualizados = 0
    for arq in sorted(DIR_EXTRACOES.glob("*/*.json")):
        modulo, aula = arq.parent.name, int(arq.stem)
        ext = json.loads(arq.read_text())["extracao"]
        for c in cartoes_da_extracao(modulo, aula, ext):
            atual = con.execute("SELECT verso, fonte FROM cartoes WHERE id=?", (c.id,)).fetchone()
            if atual is None:
                con.execute(
                    "INSERT INTO cartoes (id, modulo, aula, tipo, frente, verso, fonte) VALUES (?,?,?,?,?,?,?)",
                    (c.id, c.modulo, c.aula, c.tipo, c.frente, c.verso, c.fonte))
                novos += 1
            elif (atual["verso"], atual["fonte"]) != (c.verso, c.fonte):
                con.execute("UPDATE cartoes SET frente=?, verso=?, fonte=? WHERE id=?",
                            (c.frente, c.verso, c.fonte, c.id))
                atualizados += 1
    con.commit()
    return {"novos": novos, "atualizados": atualizados}


def pendentes(con: sqlite3.Connection, hoje: date | None = None,
              modulo: str | None = None) -> list[Cartao]:
    """Revisões vencidas + até NOVOS_POR_DIA cartões nunca estudados."""
    hoje = (hoje or date.today()).isoformat()
    filtro, args = ("AND modulo = ?", [modulo]) if modulo else ("", [])
    vencidos = con.execute(
        f"""SELECT * FROM cartoes WHERE aprendido=0 AND proxima IS NOT NULL AND proxima <= ?
            {filtro} ORDER BY proxima, modulo, aula""", [hoje, *args]).fetchall()
    ja_iniciados_hoje = con.execute(
        "SELECT COUNT(*) FROM cartoes WHERE iniciado=?", (hoje,)).fetchone()[0]
    limite = max(NOVOS_POR_DIA - ja_iniciados_hoje, 0)
    novos = con.execute(
        f"""SELECT * FROM cartoes WHERE aprendido=0 AND proxima IS NULL {filtro}
            ORDER BY modulo, aula, tipo, frente LIMIT ?""", [*args, limite]).fetchall()
    campos = Cartao.__dataclass_fields__
    return [Cartao(**{k: r[k] for k in campos}) for r in [*vencidos, *novos]]


def responder(con: sqlite3.Connection, cartao_id: str, lembrou: bool,
              hoje: date | None = None) -> None:
    """etapa = revisões acertadas em sequência.
    Acertou na etapa N (< 4): próxima revisão em INTERVALOS[N] dias.
    Acertou na etapa 4 (a revisão do dia 21): aprendido."""
    hoje = hoje or date.today()
    etapa = con.execute("SELECT etapa FROM cartoes WHERE id=?", (cartao_id,)).fetchone()["etapa"]
    con.execute("INSERT INTO historico VALUES (?,?,?,?)",
                (cartao_id, hoje.isoformat(), int(lembrou), etapa))
    con.execute("UPDATE cartoes SET iniciado=COALESCE(iniciado, ?) WHERE id=?",
                (hoje.isoformat(), cartao_id))
    if not lembrou:
        con.execute("UPDATE cartoes SET etapa=0, proxima=? WHERE id=?",
                    ((hoje + timedelta(days=1)).isoformat(), cartao_id))
    elif etapa < len(INTERVALOS):
        con.execute("UPDATE cartoes SET etapa=?, proxima=? WHERE id=?",
                    (etapa + 1, (hoje + timedelta(days=INTERVALOS[etapa])).isoformat(), cartao_id))
    else:
        con.execute("UPDATE cartoes SET aprendido=1, proxima=NULL WHERE id=?", (cartao_id,))
    con.commit()


def estatisticas(con: sqlite3.Connection, hoje: date | None = None) -> dict:
    hoje = (hoje or date.today()).isoformat()
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    return {
        "total": q("SELECT COUNT(*) FROM cartoes"),
        "nunca_estudados": q("SELECT COUNT(*) FROM cartoes WHERE proxima IS NULL AND aprendido=0"),
        "em_revisao": q("SELECT COUNT(*) FROM cartoes WHERE proxima IS NOT NULL AND aprendido=0"),
        "vencidos_hoje": q("SELECT COUNT(*) FROM cartoes WHERE aprendido=0 AND proxima <= ?", hoje),
        "aprendidos": q("SELECT COUNT(*) FROM cartoes WHERE aprendido=1"),
    }
