#!/usr/bin/env bash
# Atalho para usar o tutor sem digitar os comandos Python.
#
# Uso:
#   ./tutor.sh                    menu interativo
#   ./tutor.sh indexar  [módulo]  deixa o módulo disponível para perguntas
#   ./tutor.sh resumir  [módulo]  gera data/resumos/<módulo>.md
#   ./tutor.sh tudo     [módulo]  indexar + resumir
#   ./tutor.sh perguntar "pergunta"
#   ./tutor.sh modulos            lista os módulos encontrados
#   ./tutor.sh app                abre a interface web (perguntar, resumos, revisão)
#
# Sem [módulo], o script mostra a lista de pastas para você escolher.
# Os módulos ficam em MATERIAIS_DIR (definido no .env).

set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$RAIZ/.venv/bin/python"
export PYTHONPATH="$RAIZ/src"
# Telemetria anônima do Chroma desligada (e evita mensagens de aviso)
export ANONYMIZED_TELEMETRY=False

erro() { echo "Erro: $*" >&2; exit 1; }

[[ -x "$PY" ]] || erro "venv não encontrado. Rode: python3.14 -m venv .venv && .venv/bin/pip install -r requirements.txt"
[[ -f "$RAIZ/.env" ]] || erro ".env não encontrado. Copie .env.example para .env e preencha."

# Lê MATERIAIS_DIR do .env sem executar o arquivo
MATERIAIS_DIR="$(grep -E '^MATERIAIS_DIR=' "$RAIZ/.env" | tail -1 | cut -d= -f2-)"
[[ -d "$MATERIAIS_DIR" ]] || erro "MATERIAIS_DIR inválido no .env: '$MATERIAIS_DIR'"

listar_modulos() {
  find "$MATERIAIS_DIR" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort -V
}

escolher_modulo() {
  local -a mods
  mapfile -t mods < <(listar_modulos)
  ((${#mods[@]})) || erro "nenhum módulo em $MATERIAIS_DIR"
  echo "Módulos em $MATERIAIS_DIR:" >&2
  local PS3="Número do módulo: "
  select m in "${mods[@]}"; do
    [[ -n "${m:-}" ]] && { echo "$m"; return; }
    echo "Opção inválida." >&2
  done
  erro "nenhum módulo escolhido"   # chega aqui com Ctrl+D (fim da entrada)
}

modulo_ou_menu() {
  if [[ -n "${1:-}" ]]; then
    [[ -d "$MATERIAIS_DIR/$1" ]] || erro "módulo não encontrado: '$1' (veja ./tutor.sh modulos)"
    echo "$1"
  else
    escolher_modulo
  fi
}

rodar() { (cd "$RAIZ" && "$PY" -m tutor "$@"); }

# Nota: o módulo é sempre guardado em uma variável antes de usar (m="$(...)").
# Assim, se a escolha falhar, o "set -e" interrompe o script.
indexar() { echo ">> Indexando: $1"; rodar indexar "$1"; }
resumir() { echo ">> Resumindo: $1"; rodar resumir "$1"; }

# Interface web. "headless" evita a pergunta de e-mail que o Streamlit faz na
# primeira execução; em troca, abrimos o navegador nós mesmos quando o
# servidor responder.
abrir_app() {
  local porta=8501 url="http://localhost:8501"
  (
    for _ in $(seq 1 30); do
      if curl -s -o /dev/null "$url"; then
        xdg-open "$url" >/dev/null 2>&1 || true
        break
      fi
      sleep 1
    done
  ) &
  echo ">> Interface em $url (Ctrl+C para fechar)"
  cd "$RAIZ" && exec "$RAIZ/.venv/bin/streamlit" run app.py \
    --server.headless=true --server.address=localhost --server.port="$porta" \
    --browser.gatherUsageStats=false "$@"
}

menu() {
  local PS3="Escolha: "
  select op in "Indexar módulo" "Resumir módulo" "Indexar + resumir" "Perguntar" "Listar módulos" "Abrir interface web" "Sair"; do
    case "$REPLY" in
      1) m="$(escolher_modulo)"; indexar "$m"; break ;;
      2) m="$(escolher_modulo)"; resumir "$m"; break ;;
      3) m="$(escolher_modulo)"; indexar "$m"; resumir "$m"; break ;;
      4) read -rp "Pergunta: " q; rodar perguntar "$q"; break ;;
      5) listar_modulos; break ;;
      6) exec "$0" app ;;
      7) exit 0 ;;
      *) echo "Opção inválida." ;;
    esac
  done
}

cmd="${1:-}"
shift || true
case "$cmd" in
  "")        menu ;;
  indexar)   m="$(modulo_ou_menu "${1:-}")"; indexar "$m" ;;
  resumir)   m="$(modulo_ou_menu "${1:-}")"; resumir "$m" ;;
  tudo)      m="$(modulo_ou_menu "${1:-}")"; indexar "$m"; resumir "$m" ;;
  perguntar) [[ -n "${1:-}" ]] || erro 'uso: ./tutor.sh perguntar "sua pergunta"'; rodar perguntar "$@" ;;
  modulos)   listar_modulos ;;
  app)       abrir_app "$@" ;;
  -h|--help|ajuda) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//' ;;
  *) erro "comando desconhecido: $cmd (use ./tutor.sh ajuda)" ;;
esac
