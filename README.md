# Tutor do curso de Engenharia de IA

Base de conhecimento viva do curso: gera um resumo padronizado por módulo e um tutor (RAG) que responde perguntas citando aula e horário.

## Status
- [x] Leitura dos `.docx` das aulas (resumo + transcrição com horário)
- [x] Divisão em trechos (chunks) com metadados para citação
- [ ] Embeddings (Gemini) + Chroma
- [ ] Tutor com citação
- [ ] Resumo do módulo no template padrão

## Como rodar
```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # preencha a chave e a pasta dos materiais
.venv/bin/pytest
```

Os materiais do curso **não** ficam no repositório; o caminho vai no `.env` (`MATERIAIS_DIR`).
