"""Cliente HTTP para a API pública do ViaCEP (https://viacep.com.br)."""

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Permite trocar a base URL via env var — essencial para apontar ao WireMock
# em testes de integração sem alterar o código.
_BASE_URL = os.getenv("VIACEP_BASE_URL", "https://viacep.com.br")
VIACEP_URL = _BASE_URL.rstrip("/") + "/ws/{cep}/json/"
TIMEOUT_SECONDS = 5.0

_client: httpx.AsyncClient | None = None


async def init_client() -> None:
    """Inicializa o cliente HTTP compartilhado com pool de conexões persistentes."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=TIMEOUT_SECONDS,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )


async def close_client() -> None:
    """Fecha o cliente HTTP compartilhado no encerramento gracioso da aplicação."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


class CepNaoEncontradoError(Exception):
    """O CEP tem formato válido, mas não existe na base do ViaCEP."""


class UpstreamIndisponivelError(Exception):
    """Falha de rede, timeout ou resposta inválida do ViaCEP."""


async def consultar(cep: str) -> dict[str, Any]:
    """Consulta um CEP (8 dígitos, já normalizado) e retorna o JSON do ViaCEP."""
    url = VIACEP_URL.format(cep=cep)
    try:
        if _client is not None:
            resposta = await _client.get(url)
            resposta.raise_for_status()
            dados = resposta.json()
        else:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                resposta = await client.get(url)
                resposta.raise_for_status()
                dados = resposta.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise UpstreamIndisponivelError(str(exc)) from exc

    if not isinstance(dados, dict):
        raise UpstreamIndisponivelError("Formato de resposta inválido do ViaCEP.")

    # O ViaCEP responde 200 com {"erro": true} em dois cenários distintos:
    #   1. CEP com formato válido mas inexistente na base.
    #   2. Rate limiting / instabilidade do upstream sob alta concorrência
    #      (o ViaCEP retorna o mesmo corpo que o caso 1 — impossível distinguir
    #      via API). Se esse log aparecer para um CEP reconhecidamente válido,
    #      o provável culpado é throttling do upstream, não ausência do CEP.
    if dados.get("erro"):
        logger.warning(
            "viacep retornou {erro:true} para cep=%s — "
            "CEP inexistente ou upstream com throttling",
            cep,
        )
        raise CepNaoEncontradoError(cep)

    return dados
