from tutor.ingest import Aula
from tutor.resumo import (Consolidacao, ExemploCodigo, ExtracaoAula, Ferramenta, Termo,
                          montar_markdown)


def _ext(**kw):
    base = dict(tema_uma_linha="tema", tipo="prática", projeto_pratico="", conceitos=[],
                glossario=[], trade_offs=[], ferramentas=[], exemplos_codigo=[],
                armadilhas_boas_praticas=[])
    return ExtracaoAula(**(base | kw))


def test_markdown_tem_11_secoes_e_junta_glossario_e_ferramentas():
    aulas = [Aula("Mod", 1, "Um", "01.docx"), Aula("Mod", 2, "Dois", "02.docx")]
    ext = [
        _ext(glossario=[Termo(termo="MCP", definicao="protocolo")],
             ferramentas=[Ferramenta(nome="Zod", para_que_serve="schemas")]),
        _ext(glossario=[Termo(termo="mcp", definicao="outra")],
             ferramentas=[Ferramenta(nome="zod", para_que_serve="x")],
             exemplos_codigo=[ExemploCodigo(descricao="d", linguagem="TypeScript", codigo="x()", fonte="~min 2")]),
    ]
    c = Consolidacao(visao_geral="v", conceitos=[], trade_offs_markdown="t", projetos=[],
                     exemplos_python=[], perguntas_revisao=[])
    md = montar_markdown(aulas, ext, c, ["Leitura A"])
    for n in range(1, 12):
        assert f"## {n}. " in md
    assert "| MCP | protocolo | 01, 02 |" in md          # termo repetido vira uma linha
    assert "| Zod | schemas | 01, 02 |" in md
    assert "*Aula 02 ~min 2*" in md and "```typescript" in md
    assert "Gerado pela IA, não visto em aula" in md
    assert "- Leitura A" in md
