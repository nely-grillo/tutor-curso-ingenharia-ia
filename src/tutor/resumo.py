"""Resumo padronizado de um módulo, em duas etapas (map-reduce).

1. Extração por aula (map): para cada aula, o Gemini devolve um JSON com
   conceitos, termos, trade-offs, ferramentas, exemplos de código, armadilhas
   e perguntas, sempre com a fonte (minuto ou seção do resumo).
   O JSON fica em cache (data/extracoes/) junto com o hash da aula: rodar de
   novo só reprocessa aulas que mudaram.
2. Consolidação (reduce): tabelas (mapa, glossário, ferramentas) são montadas
   pelo Python, sem IA, a partir dos JSONs. O Gemini escreve só as partes que
   exigem síntese: visão geral, conceitos unificados, trade-offs, projetos
   práticos, exemplos em Python e perguntas de revisão.

Por que duas etapas: cada aula cabe folgada no contexto, a extração fica mais
fiel (o modelo foca em uma aula por vez) e as citações ficam precisas.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from tutor import config, gemini
from tutor.ingest import Aula, ler_modulo

log = logging.getLogger(__name__)

DIR_EXTRACOES = config.RAIZ / "data" / "extracoes"
DIR_SAIDA = config.RAIZ / "data" / "resumos"


# ---------- Etapa 1: extração por aula ----------

class Conceito(BaseModel):
    nome: str
    definicao: str
    por_que_importa: str
    fonte: str = Field(description='"~min N" ou "resumo: <seção>"')


class Termo(BaseModel):
    termo: str
    definicao: str


class TradeOff(BaseModel):
    comparacao: str = Field(description='ex.: "stdio vs HTTP"')
    resumo: str
    fonte: str


class Ferramenta(BaseModel):
    nome: str
    para_que_serve: str


class ExemploCodigo(BaseModel):
    descricao: str
    linguagem: str
    codigo: str = Field(description="código citado ou descrito na aula; não invente")
    fonte: str


class Armadilha(BaseModel):
    texto: str
    fonte: str


class ExtracaoAula(BaseModel):
    tema_uma_linha: str
    tipo: Literal["conceito", "prática", "projeto"]
    projeto_pratico: str = Field(description='nome do projeto trabalhado na aula, ou "" se nenhum')
    conceitos: list[Conceito]
    glossario: list[Termo]
    trade_offs: list[TradeOff]
    ferramentas: list[Ferramenta]
    exemplos_codigo: list[ExemploCodigo]
    armadilhas_boas_praticas: list[Armadilha]


SISTEMA_EXTRACAO = """Você extrai conhecimento de UMA aula de um curso de Engenharia de IA.
Regras:
- Use somente o conteúdo da aula fornecida. Não acrescente conhecimento externo.
- Toda fonte deve ser "~min N" (do marcador [~min N] do trecho da transcrição)
  ou "resumo: <título da seção>".
- Exemplos de código: só os que aparecem ou são descritos com precisão na aula,
  na linguagem da aula. Se a aula só descreve o código, reproduza o que for dito
  (nomes de funções, comandos) sem inventar o restante. Lista vazia se não houver.
- Escreva em português, de forma concisa."""


def texto_da_aula(aula: Aula) -> str:
    partes = [f"Aula {aula.numero:02d}: {aula.titulo}", f"Tema: {aula.tema}", aula.introducao, "", "## Resumo"]
    for s in aula.secoes:
        partes.append(f"### {s.titulo}")
        partes.extend(f"- {l}" for l in s.linhas)
    partes.append("\n## Transcrição")
    partes.extend(f"[~min {t.minuto}] {t.texto}" for t in aula.transcricao)
    return "\n".join(partes)


def extrair_aula(aula: Aula) -> ExtracaoAula:
    texto = texto_da_aula(aula)
    h = hashlib.sha1((texto + config.MODELO_LLM).encode()).hexdigest()
    cache = DIR_EXTRACOES / aula.modulo / f"{aula.numero:02d}.json"
    if cache.exists():
        dados = json.loads(cache.read_text())
        if dados.get("hash") == h:
            return ExtracaoAula.model_validate(dados["extracao"])

    log.info("Extraindo aula %02d", aula.numero)
    ext = gemini.gerar_json(texto, SISTEMA_EXTRACAO, ExtracaoAula)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"hash": h, "extracao": ext.model_dump()}, ensure_ascii=False, indent=1))
    return ext


# ---------- Etapa 2: consolidação ----------

class ConceitoConsolidado(BaseModel):
    nome: str
    definicao: str
    por_que_importa: str
    fontes: list[str] = Field(description='ex.: ["Aula 01 ~min 3", "Aula 10 resumo: Testes"]')


class ProjetoPratico(BaseModel):
    nome: str
    objetivo: str
    arquitetura: str
    passos: list[str]
    aulas: list[int]


class ExemploPython(BaseModel):
    titulo: str
    baseado_em: str = Field(description='qual exemplo/aula inspirou, ex.: "Aula 10 ~min 4"')
    explicacao: str
    codigo_python: str


class Pergunta(BaseModel):
    pergunta: str
    resposta: str
    fonte: str


class Consolidacao(BaseModel):
    visao_geral: str = Field(description="2 a 4 parágrafos")
    conceitos: list[ConceitoConsolidado]
    trade_offs_markdown: str = Field(description="tabela markdown: Comparação | Prós/contras | Quando usar | Fonte")
    projetos: list[ProjetoPratico]
    exemplos_python: list[ExemploPython] = Field(description="3 a 6 exemplos")
    perguntas_revisao: list[Pergunta] = Field(description="8 a 10 perguntas")


SISTEMA_CONSOLIDACAO = """Você consolida extrações de todas as aulas de um módulo de curso em um
resumo único. Regras:
- Use somente as extrações fornecidas; não invente fatos.
- Conceitos: una duplicados entre aulas (ex.: o mesmo conceito em 3 aulas vira 1
  conceito com 3 fontes). Fontes no formato "Aula NN ~min N" ou "Aula NN resumo: <seção>".
- Exemplos em Python: você CRIA equivalentes em Python dos exemplos das aulas
  (que podem estar em TypeScript/JS). Use bibliotecas reais e atuais; se não tiver
  certeza de uma API, escreva o código de forma simples e comente a incerteza.
- Escreva em português, didático e conciso."""


def consolidar(aulas: list[Aula], extracoes: list[ExtracaoAula]) -> Consolidacao:
    blocos = []
    for a, e in zip(aulas, extracoes):
        d = e.model_dump(exclude={"glossario", "ferramentas"})
        blocos.append(f"### Aula {a.numero:02d}: {a.titulo}\n{json.dumps(d, ensure_ascii=False)}")
    prompt = f"Módulo: {aulas[0].modulo}\n\n" + "\n\n".join(blocos)
    log.info("Consolidando %d aulas", len(aulas))
    return gemini.gerar_json(prompt, SISTEMA_CONSOLIDACAO, Consolidacao)


# ---------- Montagem do markdown (sem IA) ----------

def _celula(t: str) -> str:
    return t.replace("|", "\\|").replace("\n", " ")


def _fonte(aula: int, fonte: str) -> str:
    return f"Aula {aula:02d} {fonte}"


def montar_markdown(aulas: list[Aula], ext: list[ExtracaoAula], c: Consolidacao, leituras: list[str]) -> str:
    L: list[str] = [f"# {aulas[0].modulo}", "",
                    "> Resumo gerado automaticamente a partir das transcrições das aulas. "
                    "Fontes no formato *Aula NN ~min N* (minuto aproximado no vídeo) ou *resumo: seção*.", ""]

    L += ["## 1. Visão geral", "", c.visao_geral.strip(), ""]

    L += ["## 2. Mapa das aulas", "", "| Aula | Título | Tema | Tipo |", "|---|---|---|---|"]
    for a, e in zip(aulas, ext):
        L.append(f"| {a.numero:02d} | {_celula(a.titulo)} | {_celula(e.tema_uma_linha)} | {e.tipo} |")
    L.append("")

    L += ["## 3. Conceitos-chave", ""]
    for k in c.conceitos:
        L += [f"### {k.nome}", f"- **Definição:** {k.definicao}",
              f"- **Por que importa:** {k.por_que_importa}",
              f"- **Fontes:** {'; '.join(k.fontes)}", ""]

    L += ["## 4. Glossário", "", "| Termo | Definição | Aula |", "|---|---|---|"]
    vistos: dict[str, tuple[str, list[int]]] = {}
    for a, e in zip(aulas, ext):
        for t in e.glossario:
            chave = t.termo.strip().lower()
            if chave in vistos:
                vistos[chave][1].append(a.numero)
            else:
                vistos[chave] = (f"| {_celula(t.termo)} | {_celula(t.definicao)} ", [a.numero])
    for chave in sorted(vistos):
        linha, nums = vistos[chave]
        L.append(linha + "| " + ", ".join(f"{n:02d}" for n in sorted(set(nums))) + " |")
    L.append("")

    L += ["## 5. Trade-offs e comparações", "", c.trade_offs_markdown.strip(), ""]

    L += ["## 6. Ferramentas e tecnologias citadas", "", "| Ferramenta | Para que serve | Aulas |", "|---|---|---|"]
    ferr: dict[str, tuple[str, str, set[int]]] = {}
    for a, e in zip(aulas, ext):
        for f in e.ferramentas:
            k = f.nome.strip().lower()
            ferr.setdefault(k, (f.nome, f.para_que_serve, set()))[2].add(a.numero)
    for k in sorted(ferr):
        nome, uso, nums = ferr[k]
        L.append(f"| {_celula(nome)} | {_celula(uso)} | {', '.join(f'{n:02d}' for n in sorted(nums))} |")
    L.append("")

    L += ["## 7. Projetos práticos do módulo", ""]
    for p in c.projetos:
        L += [f"### {p.nome}", f"- **Objetivo:** {p.objetivo}", f"- **Arquitetura:** {p.arquitetura}",
              f"- **Aulas:** {', '.join(f'{n:02d}' for n in p.aulas)}", "- **Passos:**"]
        L += [f"  {i}. {s}" for i, s in enumerate(p.passos, 1)]
        L.append("")

    L += ["## 8. Exemplos de código", "", "### 8.1 Exemplos das aulas", ""]
    for a, e in zip(aulas, ext):
        for x in e.exemplos_codigo:
            L += [f"**{x.descricao}** — *{_fonte(a.numero, x.fonte)}*", "",
                  f"```{x.linguagem.lower()}", x.codigo.strip(), "```", ""]
    L += ["### 8.2 Equivalentes em Python", "",
          "> ⚠️ **Gerado pela IA, não visto em aula.** Use como referência de estudo e valide antes de usar.", ""]
    for x in c.exemplos_python:
        L += [f"**{x.titulo}** — inspirado em *{x.baseado_em}*", "", x.explicacao.strip(), "",
              "```python", x.codigo_python.strip(), "```", ""]

    L += ["## 9. Armadilhas e boas práticas", ""]
    for a, e in zip(aulas, ext):
        L += [f"- {x.texto} — *{_fonte(a.numero, x.fonte)}*" for x in e.armadilhas_boas_praticas]
    L.append("")

    L += ["## 10. Perguntas de revisão", ""]
    for i, q in enumerate(c.perguntas_revisao, 1):
        L += [f"{i}. **{q.pergunta}**", f"   <details><summary>Resposta</summary>{q.resposta} — *{q.fonte}*</details>", ""]

    L += ["## 11. Leituras recomendadas", ""]
    L += [f"- {l}" for l in leituras] or ["- (nenhuma lista de leituras encontrada)"]
    L.append("")
    return "\n".join(L)


def ler_leituras(pasta: Path) -> list[str]:
    """Títulos das indicações ("Indicação N: ...") do arquivo de leituras, se existir."""
    from docx import Document

    arq = next((f for f in pasta.rglob("*.docx") if "indica" in f.name.lower() and "node_modules" not in f.parts), None)
    if arq is None:
        return []
    return [p.text.strip().split(":", 1)[1].strip()
            for p in Document(str(arq)).paragraphs if p.text.strip().lower().startswith("indicação")]


def gerar_resumo(pasta: Path) -> Path:
    aulas = ler_modulo(pasta)
    extracoes = [extrair_aula(a) for a in aulas]
    c = consolidar(aulas, extracoes)
    md = montar_markdown(aulas, extracoes, c, ler_leituras(pasta))
    DIR_SAIDA.mkdir(parents=True, exist_ok=True)
    saida = DIR_SAIDA / f"{pasta.name}.md"
    saida.write_text(md)
    log.info("Resumo salvo em %s", saida)
    return saida
