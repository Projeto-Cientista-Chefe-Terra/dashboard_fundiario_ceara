# modules/acessoPesquisa.py
"""Tokens de acesso de pesquisadores à exportação para o QGIS.

O token é um JWT assinado com ``PESQUISA_SECRET``, um segredo só desta
ferramenta, diferente do ``JWT_SECRET`` do miniserver. Ele leva o nome do
pesquisador (``sub``), a data de expiração (``exp``) e um identificador curto
(``jti``), que serve para revogar um token antes do prazo pela variável
``PESQUISA_TOKENS_REVOGADOS``. Trocar o ``PESQUISA_SECRET`` revoga todos.

Os tokens são gerados manualmente, pela linha de comando, onde o segredo
estiver definido (no seu computador ou no console do container do dashboard)::

    python -m modules.acessoPesquisa --pesquisador "Maria Souza (UFC)" --ate 2027-03-31
    python -m modules.acessoPesquisa --pesquisador "Maria Souza (UFC)" --dias 90

Este módulo não usa o Streamlit.
"""

import argparse
import os
import secrets
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import jwt

ALGORITMO = "HS256"
AUDIENCIA = "terrace-pesquisa"
EMISSOR = "terrace"
FUSO = ZoneInfo("America/Fortaleza")
TAMANHO_MINIMO_SEGREDO = 32
VARIAVEL_SEGREDO = "PESQUISA_SECRET"
VARIAVEL_REVOGADOS = "PESQUISA_TOKENS_REVOGADOS"
ENDERECO_FERRAMENTA = "https://terrace.virtual.ufc.br/paineis/?pesquisa"


class ErroAcesso(Exception):
    """Token recusado. A mensagem pode ser mostrada ao pesquisador."""


@dataclass(frozen=True)
class Acesso:
    pesquisador: str
    expiraEm: datetime
    identificador: str


def formatarData(momento: datetime) -> str:
    return momento.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


def obterSegredo() -> str | None:
    """``PESQUISA_SECRET`` do ambiente, ou None se ausente ou curto demais (a ferramenta fica fechada)."""
    valor = (os.environ.get(VARIAVEL_SEGREDO) or "").strip()
    return valor if len(valor) >= TAMANHO_MINIMO_SEGREDO else None


def obterRevogados() -> frozenset[str]:
    """Identificadores em ``PESQUISA_TOKENS_REVOGADOS``, separados por vírgula ou espaço."""
    valor = os.environ.get(VARIAVEL_REVOGADOS) or ""
    return frozenset(parte for parte in valor.replace(",", " ").split() if parte)


def fimDoDia(dia: date) -> datetime:
    """Último segundo do dia no horário de Fortaleza: o token vale o dia inteiro."""
    return datetime.combine(dia, time(23, 59, 59), tzinfo=FUSO)


def gerarToken(pesquisador: str, expiraEm: datetime, segredo: str, agora: datetime | None = None) -> tuple[str, Acesso]:
    pesquisador = pesquisador.strip()
    if not pesquisador:
        raise ValueError("Informe o nome do pesquisador.")
    if len(segredo) < TAMANHO_MINIMO_SEGREDO:
        raise ValueError(f"{VARIAVEL_SEGREDO} precisa ter pelo menos {TAMANHO_MINIMO_SEGREDO} caracteres.")
    agora = agora or datetime.now(FUSO)
    if expiraEm <= agora:
        raise ValueError("A data de expiração já passou.")
    acesso = Acesso(pesquisador, expiraEm, secrets.token_hex(4))
    claims = {
        "sub": pesquisador,
        "iat": int(agora.timestamp()),
        "exp": int(expiraEm.timestamp()),
        "jti": acesso.identificador,
        "aud": AUDIENCIA,
        "iss": EMISSOR,
    }
    return jwt.encode(claims, segredo, algorithm=ALGORITMO), acesso


def validarToken(token: str, segredo: str, revogados: frozenset[str] = frozenset(),
                 agora: datetime | None = None) -> Acesso:
    """Confere assinatura, audiência, emissor, expiração e revogação. Recusa com ``ErroAcesso``."""
    token = "".join((token or "").split())  # tolera quebras de linha vindas do e-mail
    if not token:
        raise ErroAcesso("Informe o token de acesso.")
    try:
        claims = jwt.decode(
            token, segredo, algorithms=[ALGORITMO], audience=AUDIENCIA, issuer=EMISSOR,
            options={"verify_exp": False, "require": ["sub", "exp", "jti", "aud", "iss"]},
        )
    except jwt.PyJWTError:
        raise ErroAcesso("Token inválido. Confira se ele foi copiado por inteiro.") from None
    expiraEm = datetime.fromtimestamp(int(claims["exp"]), FUSO)
    if expiraEm <= (agora or datetime.now(FUSO)):
        raise ErroAcesso(f"Este token expirou em {formatarData(expiraEm)}. Peça um novo à equipe do Terra.Ce.")
    if claims["jti"] in revogados:
        raise ErroAcesso("Este token foi revogado. Fale com a equipe do Terra.Ce.")
    return Acesso(str(claims["sub"]), expiraEm, str(claims["jti"]))


def _lerData(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise argparse.ArgumentTypeError("use o formato AAAA-MM-DD, por exemplo 2027-03-31") from None


def main(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(
        prog="python -m modules.acessoPesquisa",
        description=f"Gera um token de acesso de pesquisador à exportação para o QGIS. Lê {VARIAVEL_SEGREDO} do ambiente.",
    )
    leitor.add_argument("--pesquisador", required=True, help='nome e instituição, ex.: "Maria Souza (UFC)"')
    validade = leitor.add_mutually_exclusive_group(required=True)
    validade.add_argument("--ate", type=_lerData, help="último dia de acesso (AAAA-MM-DD), inclusive")
    validade.add_argument("--dias", type=int, help="dias de acesso a partir de hoje, inclusive o último")
    opcoes = leitor.parse_args(argumentos)

    segredo = obterSegredo()
    if not segredo:
        print(f"Defina {VARIAVEL_SEGREDO} no ambiente, com pelo menos {TAMANHO_MINIMO_SEGREDO} caracteres.",
              file=sys.stderr)
        return 1
    dia = opcoes.ate or (datetime.now(FUSO).date() + timedelta(days=opcoes.dias))
    try:
        token, acesso = gerarToken(opcoes.pesquisador, fimDoDia(dia), segredo)
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return 1
    print(f"Pesquisador:   {acesso.pesquisador}")
    print(f"Válido até:    {formatarData(acesso.expiraEm)} (horário de Fortaleza)")
    print(f"Identificador: {acesso.identificador} (para revogar, acrescente-o a {VARIAVEL_REVOGADOS})")
    print(f"Endereço:      {ENDERECO_FERRAMENTA}")
    print()
    print(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
