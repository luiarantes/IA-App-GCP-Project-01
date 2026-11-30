"""Testes unitários do Worker Pub/Sub do BuscaCEP (ack/nack DLQ e probes)."""

import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from worker import main as worker_main


class _FakeMessage:
    def __init__(self, data: bytes, attributes: dict[str, str] | None = None, message_id: str = "msg-1") -> None:
        self.data = data
        self.attributes = attributes or {}
        self.message_id = message_id
        self.acked = False
        self.nacked = False

    def ack(self) -> None:
        self.acked = True

    def nack(self) -> None:
        self.nacked = True


def test_processar_mensagem_valida_faz_ack() -> None:
    payload = json.dumps(
        {
            "cep": "01310100",
            "encontrado": True,
            "localidade": "São Paulo",
            "uf": "SP",
            "timestamp_iso": "2026-09-23T12:00:00Z",
        }
    ).encode()
    msg = _FakeMessage(payload)

    worker_main._processar(msg)

    assert msg.acked is True
    assert msg.nacked is False


def test_processar_mensagem_invalida_faz_nack_para_dlq() -> None:
    msg = _FakeMessage(b"json-corrompido-{")

    worker_main._processar(msg)

    assert msg.acked is False
    assert msg.nacked is True


def test_health_e_readiness_probes_do_worker() -> None:
    worker_main._subscriber_ready.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), worker_main._HealthHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2) as resp:
            assert resp.status == 200

        try:
            urlopen(f"http://127.0.0.1:{port}/readyz", timeout=2)
            raise AssertionError("Esperava 503 antes de _subscriber_ready ser ativado")
        except HTTPError as err:
            try:
                assert err.code == 503
            finally:
                err.close()

        worker_main._subscriber_ready.set()
        with urlopen(f"http://127.0.0.1:{port}/readyz", timeout=2) as resp:
            assert resp.status == 200
    finally:
        worker_main._subscriber_ready.clear()
        server.shutdown()
        server.server_close()
