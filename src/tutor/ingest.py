"""Leitura dos arquivos .docx das aulas.

Cada aula tem duas partes:
  1. Resumo: título (Heading1), seções (Heading2) e tópicos (bullets).
  2. Transcrição: linhas que começam com horário, ex. "19:48 - texto" ou "17:30 texto".

Este módulo transforma um .docx em um objeto `Aula`, separando essas partes
e guardando o horário de cada trecho, que é o que permite citar a fonte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document

# "19:48 - texto" ou "17:30 texto" (aula 11 não usa o hífen)
RE_HORARIO = re.compile(r"^(\d{1,2}:\d{2})\s*(?:-\s*)?(.+)$", re.DOTALL)
# Arquivos de aula começam com o número: "01- Visão geral..."
RE_NUMERO_AULA = re.compile(r"^(\d{1,3})\s*-")


@dataclass
class SecaoResumo:
    titulo: str
    linhas: list[str] = field(default_factory=list)


# Saltos maiores que isso entre horários seguidos são tratados como pausa.
# No módulo 3 (sem pausas) os saltos ficaram entre 0 e 2 minutos.
LIMITE_PAUSA_MIN = 2


@dataclass
class TrechoTranscricao:
    horario: str
    texto: str
    minuto: int = 0  # posição estimada no vídeo, descontando pausas


@dataclass
class Aula:
    modulo: str
    numero: int
    titulo: str
    arquivo: str
    tema: str = ""  # Heading1 do resumo (frase-síntese da aula)
    introducao: str = ""
    secoes: list[SecaoResumo] = field(default_factory=list)
    transcricao: list[TrechoTranscricao] = field(default_factory=list)
    pausas_detectadas: int = 0


def numero_da_aula(caminho: Path) -> int | None:
    """Retorna o número da aula pelo nome do arquivo, ou None se não for aula."""
    m = RE_NUMERO_AULA.match(caminho.name)
    return int(m.group(1)) if m else None


def remover_sobreposicao(anterior: str, atual: str, minimo: int = 20) -> str:
    """A transcrição repete o fim de um trecho no começo do próximo.

    Ex.: "...mas não foi isso." / "O dia, mas não foi isso. O que..."
    Procuramos o maior pedaço do fim de `anterior` que aparece no início de
    `atual` (ignorando maiúsculas) e cortamos de `atual`.
    """
    a, b = anterior.lower(), atual.lower()
    limite = min(len(a), len(b), 400)  # a repetição costuma ser de 1-2 frases
    # Testa do maior para o menor; o início de `atual` pode vir com uma
    # palavra cortada, então aceitamos até 15 caracteres de "lixo" antes.
    for desloc in range(0, 16):
        for tam in range(limite - desloc, minimo - 1, -1):
            if a.endswith(b[desloc : desloc + tam]):
                return atual[desloc + tam :].lstrip(" .,;")
    return atual


def _em_minutos(horario: str) -> int:
    h, m = map(int, horario.split(":"))
    return h * 60 + m


def calcular_minutos(trechos: list[TrechoTranscricao]) -> int:
    """Preenche `minuto` de cada trecho e retorna quantas pausas foram detectadas.

    O horário do Twindmin é o do relógio. Somamos a diferença entre horários
    seguidos; se o salto passa de LIMITE_PAUSA_MIN, o vídeo estava pausado e
    contamos só 1 minuto. `% 1440` trata aulas que passam da meia-noite.
    """
    pausas = 0
    minuto = 0
    for i, t in enumerate(trechos):
        if i > 0:
            salto = (_em_minutos(t.horario) - _em_minutos(trechos[i - 1].horario)) % 1440
            if salto > LIMITE_PAUSA_MIN:
                salto = 1
                pausas += 1
            minuto += salto
        t.minuto = minuto
    return pausas


def ler_aula(caminho: Path, modulo: str) -> Aula:
    numero = numero_da_aula(caminho)
    if numero is None:
        raise ValueError(f"Não é arquivo de aula: {caminho.name}")

    doc = Document(str(caminho))
    aula = Aula(modulo=modulo, numero=numero, titulo="", arquivo=caminho.name)
    secao_atual: SecaoResumo | None = None
    intro: list[str] = []

    for p in doc.paragraphs:
        texto = p.text.strip()
        if not texto:
            continue
        estilo = p.style.name if p.style is not None else ""

        m = RE_HORARIO.match(texto)
        if m and estilo not in ("Heading 1", "Heading 2"):
            horario, conteudo = m.group(1), m.group(2).strip()
            if aula.transcricao:
                conteudo = remover_sobreposicao(aula.transcricao[-1].texto, conteudo)
            if conteudo:
                aula.transcricao.append(TrechoTranscricao(horario, conteudo))
            continue

        if aula.transcricao:
            # Texto sem horário depois que a transcrição começou: continuação.
            aula.transcricao[-1].texto += " " + texto
        elif not aula.titulo and not estilo.startswith("Heading"):
            # O primeiro parágrafo do arquivo é o título oficial da aula.
            aula.titulo = texto
        elif estilo == "Heading 1" and not aula.tema:
            aula.tema = texto
        elif estilo.startswith("Heading"):
            secao_atual = SecaoResumo(texto)
            aula.secoes.append(secao_atual)
        elif secao_atual is not None:
            secao_atual.linhas.append(texto)
        else:
            intro.append(texto)

    aula.pausas_detectadas = calcular_minutos(aula.transcricao)
    aula.introducao = "\n".join(intro)
    if not aula.titulo:
        aula.titulo = caminho.stem
    return aula


def ler_modulo(pasta: Path) -> list[Aula]:
    """Lê todas as aulas de uma pasta de módulo, em ordem.

    Arquivos sem número no começo (ex.: MCP.docx, Indicações de leitura.docx)
    são ignorados: o tutor usa somente as aulas.
    """
    modulo = pasta.name
    # rglob: alguns módulos guardam as aulas em subpastas (ex.: "Resumos e
    # transcrições"). Pastas de código (node_modules) e arquivos temporários
    # do Word ("~$...") são ignorados.
    arquivos = sorted(
        (
            f
            for f in pasta.rglob("*.docx")
            if numero_da_aula(f) is not None
            and "node_modules" not in f.parts
            and not f.name.startswith("~$")
        ),
        key=numero_da_aula,
    )
    numeros = [numero_da_aula(f) for f in arquivos]
    repetidos = sorted({n for n in numeros if numeros.count(n) > 1})
    if repetidos:
        raise ValueError(f"Aulas com número repetido em {pasta.name}: {repetidos}")
    return [ler_aula(f, modulo) for f in arquivos]
