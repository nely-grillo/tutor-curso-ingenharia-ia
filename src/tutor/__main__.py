"""Linha de comando.

  python -m tutor indexar "3 - Model Context Protocol (MCP)"
  python -m tutor perguntar "Qual a diferença entre MCP e function calling?"
"""

from __future__ import annotations

import argparse
import logging

from tutor import config
from tutor.chunking import citacao


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    p = argparse.ArgumentParser(prog="tutor")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("indexar", help="indexa um módulo (pasta dentro de MATERIAIS_DIR)")
    i.add_argument("modulo")
    q = sub.add_parser("perguntar", help="faz uma pergunta ao tutor")
    q.add_argument("pergunta")
    q.add_argument("-k", type=int, default=6, help="quantos trechos recuperar")
    args = p.parse_args()

    if args.cmd == "indexar":
        from tutor.indice import indexar_modulo

        pasta = config.MATERIAIS_DIR / args.modulo
        if not pasta.is_dir():
            raise SystemExit(f"Pasta não encontrada: {pasta}")
        print(indexar_modulo(pasta))
    else:
        from tutor.tutor import responder

        resposta, trechos = responder(args.pergunta, args.k)
        print(resposta.strip())
        print("\nFontes:")
        for n, t in enumerate(trechos, 1):
            print(f"  [{n}] {citacao(t['meta'])}  (distância {t['distancia']:.3f})")


if __name__ == "__main__":
    main()
