"""Testes de modules/acessoPesquisa.py: geração, validação e linha de comando dos tokens."""
from datetime import date, datetime, timedelta

import jwt
import pytest

from modules import acessoPesquisa as ap
from modules import apiCliente, config

SEGREDO = "segredo-de-pesquisa-com-mais-de-32-caracteres"
AGORA = datetime(2026, 11, 30, 10, 0, tzinfo=ap.FUSO)
FIM = ap.fimDoDia(date(2026, 12, 31))


def gerar(pesquisador="Maria Souza (UFC)", expiraEm=FIM, segredo=SEGREDO):
    token, _ = ap.gerarToken(pesquisador, expiraEm, segredo, agora=AGORA)
    return token


def test_tokenValidoDevolveOAcesso():
    token, gerado = ap.gerarToken("Maria Souza (UFC)", FIM, SEGREDO, agora=AGORA)
    acesso = ap.validarToken(token, SEGREDO, agora=AGORA)
    assert acesso == gerado
    assert acesso.pesquisador == "Maria Souza (UFC)"
    assert ap.formatarData(acesso.expiraEm) == "31/12/2026 23:59"
    assert len(acesso.identificador) == 8


def test_tokenValeAteOFimDoUltimoDia():
    token = gerar()
    ap.validarToken(token, SEGREDO, agora=datetime(2026, 12, 31, 23, 59, tzinfo=ap.FUSO))
    with pytest.raises(ap.ErroAcesso, match="expirou em 31/12/2026 23:59"):
        ap.validarToken(token, SEGREDO, agora=datetime(2027, 1, 1, 0, 0, tzinfo=ap.FUSO))


def test_tokenComQuebrasDeLinhaDoEmailContinuaValido():
    token = gerar()
    ap.validarToken(f"  {token[:40]}\n{token[40:]}\n", SEGREDO, agora=AGORA)


@pytest.mark.parametrize("token", ["", "   ", "abc", "a.b.c"])
def test_tokenVazioOuMalformadoERecusado(token):
    with pytest.raises(ap.ErroAcesso):
        ap.validarToken(token, SEGREDO, agora=AGORA)


def test_tokenDeOutroSegredoERecusado():
    token = gerar(segredo="outro-segredo-tambem-com-mais-de-32-caracteres")
    with pytest.raises(ap.ErroAcesso, match="inválido"):
        ap.validarToken(token, SEGREDO, agora=AGORA)


def test_tokenAlteradoERecusado():
    cabecalho, corpo, assinatura = gerar().split(".")
    claims = jwt.decode(gerar(), options={"verify_signature": False})
    claims["exp"] += 365 * 24 * 3600
    corpoAlterado = jwt.encode(claims, "x" * 32, algorithm="HS256").split(".")[1]
    with pytest.raises(ap.ErroAcesso, match="inválido"):
        ap.validarToken(f"{cabecalho}.{corpoAlterado}.{assinatura}", SEGREDO, agora=AGORA)


def test_tokenDaApiDoMiniserverNaoAbreAFerramenta():
    # Mesmo com o mesmo segredo, a audiência do token da API é outra.
    tokenApi = apiCliente.gerarToken()
    with pytest.raises(ap.ErroAcesso):
        ap.validarToken(tokenApi, config.obterSegredoJwt())


def test_tokenRevogadoERecusado():
    token, acesso = ap.gerarToken("Maria", FIM, SEGREDO, agora=AGORA)
    with pytest.raises(ap.ErroAcesso, match="revogado"):
        ap.validarToken(token, SEGREDO, frozenset({acesso.identificador}), agora=AGORA)
    ap.validarToken(token, SEGREDO, frozenset({"outro"}), agora=AGORA)


def test_naoGeraTokenSemNomeComSegredoCurtoOuJaExpirado():
    with pytest.raises(ValueError):
        ap.gerarToken("  ", FIM, SEGREDO, agora=AGORA)
    with pytest.raises(ValueError):
        ap.gerarToken("Maria", FIM, "curto", agora=AGORA)
    with pytest.raises(ValueError):
        ap.gerarToken("Maria", AGORA - timedelta(seconds=1), SEGREDO, agora=AGORA)


def test_segredoDoAmbiente(monkeypatch):
    monkeypatch.setenv(ap.VARIAVEL_SEGREDO, f"  {SEGREDO}  ")
    assert ap.obterSegredo() == SEGREDO
    monkeypatch.setenv(ap.VARIAVEL_SEGREDO, "curto")
    assert ap.obterSegredo() is None
    monkeypatch.delenv(ap.VARIAVEL_SEGREDO)
    assert ap.obterSegredo() is None


def test_revogadosDoAmbiente(monkeypatch):
    monkeypatch.setenv(ap.VARIAVEL_REVOGADOS, "a1b2c3d4, e5f6a7b8 0c0c0c0c")
    assert ap.obterRevogados() == {"a1b2c3d4", "e5f6a7b8", "0c0c0c0c"}
    monkeypatch.delenv(ap.VARIAVEL_REVOGADOS)
    assert ap.obterRevogados() == frozenset()


def test_linhaDeComandoGeraTokenValido(monkeypatch, capsys):
    monkeypatch.setenv(ap.VARIAVEL_SEGREDO, SEGREDO)
    assert ap.main(["--pesquisador", "Maria Souza (UFC)", "--ate", "2099-03-31"]) == 0
    saida = capsys.readouterr().out
    assert "Válido até:    31/03/2099 23:59" in saida and ap.ENDERECO_FERRAMENTA in saida
    token = saida.strip().splitlines()[-1]
    assert ap.validarToken(token, SEGREDO).pesquisador == "Maria Souza (UFC)"


def test_linhaDeComandoPorDias(monkeypatch, capsys):
    monkeypatch.setenv(ap.VARIAVEL_SEGREDO, SEGREDO)
    assert ap.main(["--pesquisador", "Maria", "--dias", "30"]) == 0
    token = capsys.readouterr().out.strip().splitlines()[-1]
    esperado = datetime.now(ap.FUSO).date() + timedelta(days=30)
    assert ap.validarToken(token, SEGREDO).expiraEm.date() == esperado


def test_linhaDeComandoSemSegredoFalha(monkeypatch, capsys):
    monkeypatch.delenv(ap.VARIAVEL_SEGREDO, raising=False)
    assert ap.main(["--pesquisador", "Maria", "--dias", "30"]) == 1
    assert ap.VARIAVEL_SEGREDO in capsys.readouterr().err


def test_linhaDeComandoRecusaDataPassadaOuMalformada(monkeypatch, capsys):
    monkeypatch.setenv(ap.VARIAVEL_SEGREDO, SEGREDO)
    assert ap.main(["--pesquisador", "Maria", "--ate", "2020-01-01"]) == 1
    with pytest.raises(SystemExit):
        ap.main(["--pesquisador", "Maria", "--ate", "31/03/2027"])
