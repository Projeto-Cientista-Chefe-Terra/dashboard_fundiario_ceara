# app.py
"""Ponto de entrada do dashboard: configuração da página, menu lateral e página ativa.

Com ``?pesquisa`` no endereço, abre a ferramenta de pesquisadores, sem o menu.
"""

import streamlit as st

st.set_page_config(
    page_title="Dashboard",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="collapsed",
)

from modules import ferramentaPesquisa, navegacao  # noqa: E402
from modules.componentesUi import aplicarCss, tituloPagina  # noqa: E402

aplicarCss()
st.logo("./assets/Frame 18.png", size="large")

if ferramentaPesquisa.foiSolicitada():
    tituloPagina(ferramentaPesquisa.TITULO)
    ferramentaPesquisa.renderizar()
else:
    paginaAtual = navegacao.obterPaginaAtual()
    navegacao.renderizarMenu(paginaAtual)
    if paginaAtual.titulo:
        tituloPagina(paginaAtual.titulo)
    paginaAtual.renderizar()
