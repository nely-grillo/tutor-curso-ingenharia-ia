# Tutor do curso de Engenharia de IA

Base de conhecimento viva do curso: gera um resumo padronizado por módulo e um tutor (RAG) que responde perguntas citando aula e horário.

## Status
- [x] Leitura dos `.docx` das aulas (resumo + transcrição com horário)
- [x] Divisão em trechos (chunks) com metadados para citação
- [x] Embeddings (Gemini `gemini-embedding-001`) + Chroma local, com indexação incremental (hash por trecho)
- [x] Tutor com citação (Gemini `gemini-3.5-flash-lite`), linha de comando
- [x] Flashcards com revisão espaçada (1, 3, 7, 21 dias)
- [x] Interface web (Streamlit)
- [x] Resumo do módulo no template padrão (extração por aula em JSON + consolidação), salvo em `data/resumos/`

## Como rodar
```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # preencha a chave e a pasta dos materiais
.venv/bin/pytest
```

## Interface web
```bash
./tutor.sh app      # abre http://localhost:8501
```
Abas: **Perguntar** (tutor com fontes), **Resumos** (lê `data/resumos/`) e **Revisão** (flashcards).

### Flashcards e revisão espaçada
- Gerados sem IA (custo zero) a partir dos conceitos e do glossário extraídos pelo `resumir`.
- Revisões nos dias 1, 3, 7 e 21 após o primeiro estudo; "Não lembrei" volta ao início.
- Até 15 cartões novos por dia. Progresso em `data/revisao.db` (SQLite local).

## Uso rápido (script)
```bash
./tutor.sh                         # menu interativo
./tutor.sh modulos                 # lista os módulos em MATERIAIS_DIR
./tutor.sh tudo "2- Api de IA Generativa e Prompt Engineering"   # indexar + resumir
./tutor.sh perguntar "O que é prompt chaining?"
./tutor.sh ajuda
```
Sem o nome do módulo, o script mostra a lista para escolher.

## Uso (comandos Python)
```bash
export PYTHONPATH=src
.venv/bin/python -m tutor indexar "3 - Model Context Protocol (MCP)"
.venv/bin/python -m tutor resumir "3 - Model Context Protocol (MCP)"
.venv/bin/python -m tutor perguntar "Qual a diferença entre MCP e function calling?"
```

A citação mostra aula, minuto estimado no vídeo (descontando pausas > 2 min), horário original da transcrição e o início da fala, ex.:
`Aula 01, ~min 3 (19:51): "function calling é extremamente mais simples que um..."`

## Limitações
- Free tier do Gemini: a primeira indexação de um módulo leva alguns minutos por causa do limite de requisições (há retentativa automática).
- O minuto no vídeo é aproximado (precisão de minuto; pausas curtas não são detectadas).

Os materiais do curso **não** ficam no repositório; o caminho vai no `.env` (`MATERIAIS_DIR`).
