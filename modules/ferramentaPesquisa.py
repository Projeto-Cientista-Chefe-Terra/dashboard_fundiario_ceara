# modules/ferramentaPesquisa.py
"""Ferramenta de pesquisadores: exportação para o QGIS, fora do menu e só com token.

A ferramenta abre no endereço do dashboard com ``?pesquisa`` (por exemplo
``/paineis/?pesquisa``) e não aparece no menu. Antes de mostrar a exportação,
pede o token gerado por ``acessoPesquisa`` e confere de novo a cada interação,
para o acesso terminar na hora em que o token expira. Sem ``PESQUISA_SECRET``
no ambiente, a ferramenta fica fechada.
"""

from datetime import datetime

import streamlit as st

from modules import acessoPesquisa, paginaExportarQgis
from modules.componentesUi import paragrafoInformativo

PARAMETRO_URL = "pesquisa"
CHAVE_FERRAMENTA = "pesquisaFerramenta"
CHAVE_TOKEN = "pesquisaToken"
CHAVE_MENSAGEM = "pesquisaMensagem"
TITULO = "Exportação para o QGIS"


def foiSolicitada() -> bool:
    """Se a sessão abriu com ``?pesquisa``. Fica guardado na sessão, caso o parâmetro vazio se perca."""
    if PARAMETRO_URL in st.query_params:
        st.session_state[CHAVE_FERRAMENTA] = True
    return st.session_state.get(CHAVE_FERRAMENTA, False)


def registrar(texto: str) -> None:
    """Linha no log do container (visível no Portainer), para saber quem usou a ferramenta."""
    print(f"[pesquisa] {datetime.now(acessoPesquisa.FUSO):%Y-%m-%d %H:%M:%S} {texto}", flush=True)


def acessoAtual(segredo: str) -> acessoPesquisa.Acesso | None:
    """Acesso do token guardado na sessão. Token que expirou ou foi revogado sai da sessão."""
    token = st.session_state.get(CHAVE_TOKEN)
    if not token:
        return None
    try:
        return acessoPesquisa.validarToken(token, segredo, acessoPesquisa.obterRevogados())
    except acessoPesquisa.ErroAcesso as erro:
        st.session_state.pop(CHAVE_TOKEN, None)
        st.session_state[CHAVE_MENSAGEM] = str(erro)
        return None


def _entrar(segredo: str) -> None:
    token = st.session_state.get("pesquisaTokenDigitado", "")
    try:
        acesso = acessoPesquisa.validarToken(token, segredo, acessoPesquisa.obterRevogados())
    except acessoPesquisa.ErroAcesso as erro:
        st.session_state[CHAVE_MENSAGEM] = str(erro)
        return
    st.session_state[CHAVE_TOKEN] = token
    st.session_state.pop(CHAVE_MENSAGEM, None)
    registrar(f"entrada {acesso.identificador} ({acesso.pesquisador}), válido até {acessoPesquisa.formatarData(acesso.expiraEm)}")


def _sair() -> None:
    st.session_state.pop(CHAVE_TOKEN, None)
    st.session_state.pop(CHAVE_MENSAGEM, None)


def pedirToken(segredo: str) -> None:
    col1, col2 = st.columns([8, 3])  # as mesmas margens da exportação
    with col2:
        paragrafoInformativo(
            "Ferramenta de acesso restrito a pesquisadores. Informe o token de acesso recebido da "
            "equipe do Terra.Ce. Cada token tem data de expiração."
        )
    with col1:
        with st.form("pesquisaEntrada", border=False, enter_to_submit=True):
            st.text_input("Token de acesso", type="password", key="pesquisaTokenDigitado")
            st.form_submit_button("Entrar", icon=":material/key:", type="primary", on_click=_entrar, args=(segredo,))
        mensagem = st.session_state.get(CHAVE_MENSAGEM)
        if mensagem:
            st.error(mensagem)


def renderizar() -> None:
    segredo = acessoPesquisa.obterSegredo()
    if not segredo:
        st.info("A ferramenta de pesquisadores não está habilitada neste servidor.")
        return
    acesso = acessoAtual(segredo)
    if acesso is None:
        pedirToken(segredo)
        return
    col1, col2 = st.columns([8, 3])
    with col1:
        st.caption(f"Acesso de **{acesso.pesquisador}**, válido até {acessoPesquisa.formatarData(acesso.expiraEm)}.")
    with col2:
        st.button("Encerrar acesso", icon=":material/logout:", on_click=_sair, width="stretch")
    paginaExportarQgis.renderizar(
        aoPedir=lambda pedido: registrar(f"pacote {acesso.identificador} ({acesso.pesquisador}): {pedido}")
    )
