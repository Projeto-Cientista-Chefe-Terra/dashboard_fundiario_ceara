"""Testes da ferramenta de pesquisadores no app: fora do menu, só com ``?pesquisa`` e token válido."""
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from modules import acessoPesquisa, ferramentaPesquisa, navegacao
from tests.conftest import SEGREDO_PESQUISA, tokenDePesquisa

BOTAO_GERAR = "Gerar arquivos para o QGIS"


@pytest.fixture
def segredoDefinido(monkeypatch):
    monkeypatch.setenv(acessoPesquisa.VARIAVEL_SEGREDO, SEGREDO_PESQUISA)


def _ferramenta():
    at = AppTest.from_file("app.py", default_timeout=60)
    at.query_params[ferramentaPesquisa.PARAMETRO_URL] = ""
    return at


def _temExportacao(at):
    return any(b.label == BOTAO_GERAR for b in at.button)


def _entrar(at, token):
    at.text_input(key="pesquisaTokenDigitado").input(token)
    at.button[0].click().run()  # o botão Entrar do formulário


def test_exportacaoNaoEstaNoMenu(miniserverSimulado):
    assert "exportarQgis" not in navegacao.PAGINAS_POR_CHAVE
    at = AppTest.from_file("app.py", default_timeout=60)
    at.run()
    assert not any("QGIS" in (b.label or "") for b in at.button)


def test_paginaAntigaNaSessaoVoltaAoInicio(miniserverSimulado, segredoDefinido):
    at = AppTest.from_file("app.py", default_timeout=60)
    at.session_state[navegacao.CHAVE_SESSAO] = "exportarQgis"
    at.run()
    assert not at.exception and not _temExportacao(at)


def test_semSegredoAFerramentaFicaFechada(miniserverSimulado):
    at = _ferramenta()
    at.run()
    assert not at.exception
    assert "não está habilitada" in at.info[0].value
    assert not at.text_input and not _temExportacao(at)


def test_semTokenPedeOTokenENaoChamaAApi(miniserverSimulado, segredoDefinido):
    at = _ferramenta()
    at.run()
    assert not at.exception
    assert at.text_input(key="pesquisaTokenDigitado").label == "Token de acesso"
    assert not _temExportacao(at) and not at.sidebar.button
    assert miniserverSimulado.call_count == 0


def test_tokenValidoAbreAExportacao(miniserverSimulado, segredoDefinido, capsys):
    at = _ferramenta()
    at.run()
    _entrar(at, tokenDePesquisa("Maria Souza (UFC)"))
    assert not at.exception, [e.value for e in at.exception]
    assert _temExportacao(at)
    assert "Maria Souza (UFC)" in at.caption[0].value
    assert "[pesquisa]" in capsys.readouterr().out


@pytest.mark.parametrize(("token", "mensagem"), [
    ("nao-e-um-token", "inválido"),
    (tokenDePesquisa(segredo="outro-segredo-que-tambem-tem-32-caracteres"), "inválido"),
    (tokenDePesquisa(dias=-1), "expirou"),
])
def test_tokenRecusadoMostraOMotivo(miniserverSimulado, segredoDefinido, token, mensagem):
    at = _ferramenta()
    at.run()
    _entrar(at, token)
    assert not at.exception
    assert mensagem in at.error[0].value
    assert not _temExportacao(at)


def test_tokenRevogadoERecusado(miniserverSimulado, segredoDefinido, monkeypatch):
    token, acesso = acessoPesquisa.gerarToken("Maria", acessoPesquisa.fimDoDia(date(2099, 1, 1)),
                                              SEGREDO_PESQUISA)
    monkeypatch.setenv(acessoPesquisa.VARIAVEL_REVOGADOS, acesso.identificador)
    at = _ferramenta()
    at.run()
    _entrar(at, token)
    assert "revogado" in at.error[0].value and not _temExportacao(at)


def test_tokenQueExpiraDuranteASessaoFechaOAcesso(miniserverSimulado, segredoDefinido):
    at = _ferramenta()
    at.session_state[ferramentaPesquisa.CHAVE_TOKEN] = tokenDePesquisa(dias=-1)
    at.run()
    assert not _temExportacao(at)
    assert "expirou" in at.error[0].value
    assert ferramentaPesquisa.CHAVE_TOKEN not in at.session_state


def test_encerrarAcessoVoltaAoPedidoDeToken(miniserverSimulado, segredoDefinido):
    at = _ferramenta()
    at.session_state[ferramentaPesquisa.CHAVE_TOKEN] = tokenDePesquisa()
    at.run()
    assert _temExportacao(at)
    [sair] = [b for b in at.button if b.label == "Encerrar acesso"]
    sair.click().run()
    assert not _temExportacao(at) and at.text_input
