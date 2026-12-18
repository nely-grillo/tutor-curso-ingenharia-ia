"""Interface web local (Streamlit): perguntar, ler resumos e revisar flashcards.

Fica na raiz do projeto (fora de src/tutor) porque o Streamlit coloca a pasta
do script no sys.path: dentro de src/tutor, "import tutor" pegaria o arquivo
tutor.py em vez do pacote.

Rodar:  ./tutor.sh app   (abre em http://localhost:8501)

Só "Perguntar" usa a API do Gemini (2 chamadas por pergunta).
Resumos e Revisão leem arquivos locais: custo zero de cota.
"""

from __future__ import annotations

import streamlit as st

from tutor import config, flashcards as fc

st.set_page_config(page_title="Tutor do curso", page_icon="📚", layout="wide")
st.title("📚 Tutor do curso de Engenharia de IA")

aba_perg, aba_res, aba_rev = st.tabs(["Perguntar", "Resumos", "Revisão"])

# ---------------- Perguntar ----------------
with aba_perg:
    with st.form("pergunta"):
        pergunta = st.text_area("Sua pergunta", placeholder="Ex.: Qual a diferença entre MCP e function calling?")
        k = st.slider("Trechos recuperados", 3, 12, 6,
                      help="Mais trechos = mais contexto para a resposta, porém mais tokens.")
        enviar = st.form_submit_button("Perguntar")
    if enviar and pergunta.strip():
        from tutor.chunking import citacao
        from tutor.tutor import responder

        with st.spinner("Buscando nas aulas e gerando a resposta..."):
            try:
                resposta, trechos = responder(pergunta.strip(), k)
            except Exception as e:  # limite do free tier, rede etc.
                st.error(f"Não consegui responder agora: {e}")
                st.stop()
        st.markdown(resposta)
        st.subheader("Fontes")
        for n, t in enumerate(trechos, 1):
            with st.expander(f"[{n}] {citacao(t['meta'])} — distância {t['distancia']:.3f}"):
                st.caption(f"{t['meta']['modulo']} · {t['meta']['titulo_aula']}")
                st.write(t["texto"])

# ---------------- Resumos ----------------
with aba_res:
    dir_res = config.RAIZ / "data" / "resumos"
    arquivos = sorted(dir_res.glob("*.md")) if dir_res.exists() else []
    if not arquivos:
        st.info("Nenhum resumo ainda. Gere com: ./tutor.sh resumir")
    else:
        escolha = st.selectbox("Módulo", arquivos, format_func=lambda p: p.stem)
        st.download_button("Baixar .md", escolha.read_bytes(), file_name=escolha.name)
        st.markdown(escolha.read_text(), unsafe_allow_html=True)  # <details> das perguntas

# ---------------- Revisão ----------------
with aba_rev:
    con = fc.conectar()
    sinc = fc.sincronizar(con)
    if sinc["novos"]:
        st.toast(f"{sinc['novos']} cartões novos criados a partir dos resumos.")

    stats = fc.estatisticas(con)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Para hoje (revisões)", stats["vencidos_hoje"])
    c2.metric("Nunca estudados", stats["nunca_estudados"])
    c3.metric("Em revisão", stats["em_revisao"])
    c4.metric("Aprendidos", stats["aprendidos"])
    st.caption(f"Revisões nos dias {', '.join(map(str, fc.DIAS_DESDE_INICIO))} após o primeiro estudo. "
               f"Até {fc.NOVOS_POR_DIA} cartões novos por dia.")

    modulos = [r[0] for r in con.execute("SELECT DISTINCT modulo FROM cartoes ORDER BY modulo")]
    filtro = st.selectbox("Filtrar por módulo", ["Todos", *modulos])
    fila = fc.pendentes(con, modulo=None if filtro == "Todos" else filtro)

    if not fila:
        st.success("Nada para revisar agora. Volte amanhã! 🎉")
    else:
        cartao = fila[0]
        st.write(f"**{len(fila)}** cartão(ões) na fila de hoje")
        with st.container(border=True):
            st.caption(f"{cartao.modulo} · {cartao.fonte} · "
                       f"{'novo' if cartao.proxima is None else f'revisão {cartao.etapa}'}")
            st.markdown(f"### {cartao.frente}")
            chave = f"mostrar_{cartao.id}"
            if not st.session_state.get(chave):
                if st.button("Mostrar resposta", type="primary"):
                    st.session_state[chave] = True
                    st.rerun()
            else:
                st.markdown(cartao.verso)
                b1, b2 = st.columns(2)
                if b1.button("✅ Lembrei", use_container_width=True):
                    fc.responder(con, cartao.id, True)
                    st.rerun()
                if b2.button("❌ Não lembrei", use_container_width=True):
                    fc.responder(con, cartao.id, False)
                    st.rerun()
