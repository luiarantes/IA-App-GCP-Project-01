"""Testes da API BuscaCEP.

A chamada ao ViaCEP é substituída por dublês (monkeypatch) para que os testes
rodem sem acesso à internet e sem depender do serviço externo.
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import viacep
from app.main import app, coletar_metricas

client = TestClient(app)

ENDERECO_VIACEP = {
    "cep": "01310-100",
    "logradouro": "Avenida Paulista",
    "complemento": "de 612 a 1510 - lado par",
    "bairro": "Bela Vista",
    "localidade": "São Paulo",
    "uf": "SP",
    "ddd": "11",
}


def test_cep_valido_retorna_endereco(monkeypatch):
    async def consultar_fake(cep):
        assert cep == "01310100"
        return ENDERECO_VIACEP

    monkeypatch.setattr(viacep, "consultar", consultar_fake)

    resposta = client.get("/api/cep/01310-100")

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["cep"] == "01310-100"
    assert corpo["logradouro"] == "Avenida Paulista"
    assert corpo["localidade"] == "São Paulo"
    assert corpo["uf"] == "SP"


def test_cep_com_formato_invalido_retorna_400():
    resposta = client.get("/api/cep/123")

    assert resposta.status_code == 400
    assert "inválido" in resposta.json()["detail"]


def test_cep_inexistente_retorna_404(monkeypatch):
    async def consultar_fake(cep):
        raise viacep.CepNaoEncontradoError(cep)

    monkeypatch.setattr(viacep, "consultar", consultar_fake)

    resposta = client.get("/api/cep/99999-999")

    assert resposta.status_code == 404


def test_upstream_indisponivel_retorna_502(monkeypatch):
    async def consultar_fake(cep):
        raise viacep.UpstreamIndisponivelError("timeout")

    monkeypatch.setattr(viacep, "consultar", consultar_fake)

    resposta = client.get("/api/cep/01310-100")

    assert resposta.status_code == 502


def test_healthz():
    resposta = client.get("/healthz")

    assert resposta.status_code == 200
    assert resposta.json()["status"] == "ok"


def test_readyz():
    resposta = client.get("/readyz")

    assert resposta.status_code == 200


def test_metrics_expoe_formato_prometheus():
    client.get("/api/cep/123")
    client.get("/healthz")
    client.get("/readyz")

    resposta = client.get("/metrics")

    assert resposta.status_code == 200
    assert "http_requests_total" in resposta.text
    assert 'path="/healthz"' not in resposta.text
    assert 'path="/readyz"' not in resposta.text
    assert 'path="/metrics"' not in resposta.text


def test_excecao_nao_tratada_registra_status_500_em_metricas(monkeypatch):
    async def consultar_falha(_cep):
        raise RuntimeError("falha inesperada")

    monkeypatch.setattr(viacep, "consultar", consultar_falha)

    with TestClient(app, raise_server_exceptions=False) as client_500:
        resposta = client_500.get("/api/cep/01310-100")

    assert resposta.status_code == 500
    metricas = client.get("/metrics").text
    assert 'http_requests_total{method="GET",path="/api/cep/{cep}",status="500"}' in metricas


def test_cancelled_error_nao_incrementa_status_500():
    def _linhas_http_requests(texto: str) -> list[str]:
        return [ln for ln in texto.splitlines() if ln.startswith("http_requests_total")]

    antes = _linhas_http_requests(client.get("/metrics").text)

    async def _executar():
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/cep/01310-100",
            "raw_path": b"/api/cep/01310-100",
            "query_string": b"",
            "headers": [],
        }
        req = Request(scope)

        async def _call_next_cancelado(_request):
            raise asyncio.CancelledError()

        await coletar_metricas(req, _call_next_cancelado)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_executar())

    depois = _linhas_http_requests(client.get("/metrics").text)
    assert antes == depois


def test_lifespan_inicializa_e_fecha_cliente_viacep():
    assert viacep._client is None
    with TestClient(app) as tc:
        assert viacep._client is not None
        resp = tc.get("/healthz")
        assert resp.status_code == 200
    assert viacep._client is None


def test_frontend_na_raiz():
    resposta = client.get("/")

    assert resposta.status_code == 200
    assert "BuscaCEP" in resposta.text


def test_rota_inexistente_normaliza_cardinalidade_prometheus():
    resposta = client.get("/rota-inexistente-aleatoria-12345")

    assert resposta.status_code == 404
    metricas = client.get("/metrics").text
    assert 'path="__unmatched__"' in metricas
    assert "/rota-inexistente-aleatoria-12345" not in metricas
