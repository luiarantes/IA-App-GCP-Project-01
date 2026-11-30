"""Testes unitários do publicador Pub/Sub (`app/publisher.py`)."""

import json
import threading
import time
from typing import Any

from app import publisher


class _FakeFuture:
    def __init__(self, exc: Exception | None = None) -> None:
        self._exc = exc
        self.callbacks: list[Any] = []

    def add_done_callback(self, fn: Any) -> None:
        self.callbacks.append(fn)
        fn(self)

    def exception(self) -> Exception | None:
        return self._exc


class _FakePublisherClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, bytes, dict[str, Any]]] = []

    def topic_path(self, project_id: str, topic_id: str) -> str:
        return f"projects/{project_id}/topics/{topic_id}"

    def publish(self, topic_path: str, data: bytes, **attrs: Any) -> _FakeFuture:
        self.published.append((topic_path, data, attrs))
        return _FakeFuture()


def test_publicar_consulta_noop_quando_project_id_vazio(monkeypatch) -> None:
    chamado = False

    def _fake_get_client():
        nonlocal chamado
        chamado = True
        return _FakePublisherClient()

    monkeypatch.setattr(publisher, "_PROJECT_ID", "")
    monkeypatch.setattr(publisher, "_get_client", _fake_get_client)

    publisher.publicar_consulta("01310100", encontrado=True, dados={"localidade": "São Paulo", "uf": "SP"})

    assert chamado is False


def test_publicar_consulta_envia_payload_json_e_localidade(monkeypatch) -> None:
    fake_client = _FakePublisherClient()
    monkeypatch.setattr(publisher, "_PROJECT_ID", "proj-teste")
    monkeypatch.setattr(publisher, "_TOPIC_ID", "cep-consultado")
    monkeypatch.setattr(publisher, "_get_client", lambda: fake_client)

    publisher.publicar_consulta(
        "01310100",
        encontrado=True,
        dados={"localidade": "São Paulo", "uf": "SP"},
    )

    assert len(fake_client.published) == 1
    topic_path, raw_payload, _attrs = fake_client.published[0]
    assert topic_path == "projects/proj-teste/topics/cep-consultado"
    evento = json.loads(raw_payload.decode("utf-8"))
    assert evento["cep"] == "01310100"
    assert evento["encontrado"] is True
    assert evento["localidade"] == "São Paulo"
    assert evento["uf"] == "SP"
    assert "timestamp_iso" in evento


def test_publicar_consulta_nao_encontrado_omite_localidade(monkeypatch) -> None:
    fake_client = _FakePublisherClient()
    monkeypatch.setattr(publisher, "_PROJECT_ID", "proj-teste")
    monkeypatch.setattr(publisher, "_TOPIC_ID", "cep-consultado")
    monkeypatch.setattr(publisher, "_get_client", lambda: fake_client)

    publisher.publicar_consulta("99999999", encontrado=False)

    assert len(fake_client.published) == 1
    _, raw_payload, _ = fake_client.published[0]
    evento = json.loads(raw_payload.decode("utf-8"))
    assert evento["cep"] == "99999999"
    assert evento["encontrado"] is False
    assert "localidade" not in evento
    assert "uf" not in evento


def test_get_client_inicializacao_thread_safe(monkeypatch) -> None:
    instancias_criadas = 0
    instancia_lock = threading.Lock()

    class _SlowFakePublisher:
        def __init__(self) -> None:
            nonlocal instancias_criadas
            time.sleep(0.02)
            with instancia_lock:
                instancias_criadas += 1

    import google.cloud.pubsub_v1 as pubsub_v1

    monkeypatch.setattr(publisher, "_client", None)
    monkeypatch.setattr(pubsub_v1, "PublisherClient", _SlowFakePublisher)

    resultados: list[Any] = []
    barreira = threading.Barrier(5)

    def _worker() -> None:
        barreira.wait()
        resultados.append(publisher._get_client())

    threads = [threading.Thread(target=_worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert instancias_criadas == 1
    assert len({id(r) for r in resultados}) == 1
    monkeypatch.setattr(publisher, "_client", None)
