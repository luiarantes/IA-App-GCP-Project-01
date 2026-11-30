# Changelog

Todas as alterações notáveis deste projeto serão documentadas neste arquivo.

O formato é baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/)
e este projeto adere ao [Semantic Versioning](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [1.0.1] - 2026-11-30

### Security
- **containers & k8s**: Padronização do `Dockerfile` com UID numérico não-root (`10001`) e diretórios `/app` somente leitura (`chmod -R a+rX`), combinada a `securityContext` endurecido nos Deployments `buscacep-api` e `buscacep-worker` (`runAsNonRoot: true`, `runAsUser: 10001`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `seccompProfile: RuntimeDefault`).
- **build**: Expansão do `.dockerignore` excluindo `.git`, `notas-privadas`, `wiremock`, `k8s` e caches locais do contexto de build; sanitização de comentários no `.gitignore`.

### Fixed
- **observability**: Correção no middleware `coletar_metricas` (`app/main.py`) para capturar exceções não tratadas (`except Exception:`) e contabilizar `status="500"` em `http_requests_total` e `http_request_duration_seconds` sem gerar falsos positivos em desconexões de cliente (`asyncio.CancelledError`), excluindo rotas internas de infraestrutura (`/healthz`, `/readyz`, `/metrics`).
- **viacep**: Reuso de pool de conexões persistentes (`httpx.AsyncClient`) inicializado e encerrado via FastAPI `lifespan` (`app/viacep.py` e `app/main.py`), eliminando handshakes TCP/TLS a cada consulta.
- **publisher**: Proteção da inicialização lazy de `PublisherClient` em `app/publisher.py` com `threading.Lock` (double-checked locking) evitando race conditions em requisições concorrentes.
- **worker**: Substituição de `HTTPServer` por `ThreadingHTTPServer` e tratamento gracioso de `SIGTERM`/`SIGINT` com espera interrompível (`shutdown_requested.wait`), cancelamento do stream Pub/Sub, desligamento do health server e flush dos provedores OpenTelemetry (`worker/main.py`).
- **frontend**: Validação de 8 dígitos antes do `fetch` em `static/index.html`, evitando requisições vazias com erro genérico `404 Not Found`.
- **tests & ci**: Fechamento explícito do `HTTPError` em `tests/test_worker.py` (eliminando `ResourceWarning`), adição de `concurrency:` em `.github/workflows/deploy.yml`, alinhamento de `pyproject.toml` para Python 3.12 (`py312` / `3.12`) e atualização de `DESENVOLVIMENTO.md`.

### Added
- **tests & ci**: Execução automatizada da suíte de integração WireMock (`tests/integration/`) no job `integration` de `.github/workflows/ci.yml`, cobertura de testes para registro de erros 500, desconexão `CancelledError`, exclusão de rotas de probe, ciclo de vida `lifespan` (`tests/test_api.py`) e nova suíte dedicada `tests/test_publisher.py` (no-op, payload JSON e inicialização thread-safe).

## [1.0.0] - 2026-11-28

### Security
- **ci/cd**: Remoção de `PROJECT_ID`, `WIF_PROVIDER` (com Project Number) e `DEPLOY_SA` hardcoded em `.github/workflows/deploy.yml` e `k8s/serviceaccount.yaml`, passando a consumir GitHub Secrets (`GCP_PROJECT_ID`, `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_DEPLOY_SERVICE_ACCOUNT`) e substituição de `PROJECT_ID_PLACEHOLDER` durante o deploy.

### Fixed
- **worker**: Substituição do `message.ack()` incondicional no bloco `finally` por `ack()` apenas em sucesso e `nack()` em exceções, habilitando retries reais e encaminhamento à Dead Letter Queue (`cep-consultado-dlq`).
- **worker**: Vinculação da readiness probe (`/readyz`) ao estado ativo do subscriber Pub/Sub (retornando HTTP 503 antes da inicialização ou após queda do stream).
- **api**: Correção de duplicação de logs OTLP removendo handlers redundantes em loggers filhos propagados ao root logger.
- **api**: Normalização de rotas não casadas (`404`) como `path="__unmatched__"` nas métricas Prometheus para prevenir explosão de cardinalidade.
- **telemetry**: Habilitação de dual-export simultâneo de traces (OTLP Collector + Google Cloud Trace no GCP) na API e no Worker.
- **k8s**: Adição de `startupProbe` nos deployments da API e do Worker e ajuste de recursos do Worker (`128Mi/256Mi`) compatível com OpenTelemetry e Pyroscope.
- **ci/cd**: Inclusão da checagem estática `mypy .` e execução completa dos testes unitários (`pytest -m "not integration"`) no workflow `.github/workflows/deploy.yml`.

### Added
- **tests**: Adição de testes unitários para o Worker (`tests/test_worker.py` cobrindo `ack`, `nack` para DLQ e probes `/healthz`/`/readyz`) e validação de normalização de cardinalidade em `tests/test_api.py`.

### Changed
- **hpa**: Implementação de políticas de amortecimento (`behavior`) com `stabilizationWindowSeconds: 60` no scale-up e `300s` no scale-down, com ajuste do target de utilização de CPU para 80%, eliminando flapping decorrente de oscilações transitórias de probes e telemetria.
- **k8s**: Migração de todos os manifestos Kubernetes (`deployment-api`, `deployment-worker`, `service`, `hpa`, `serviceaccount`, `podmonitoring`) do namespace `default` para o namespace isolado `apps`.
- **telemetry**: Atualização dos endpoints de telemetria para FQDNs entre namespaces (`otel-collector.observability:4318` e `pyroscope.observability:4040`).
- **ci/cd**: Alinhamento do workflow `.github/workflows/deploy.yml` para deployment direcionado no namespace `apps` com criação declarativa e idempotente.

## [0.4.0] - 2026-09-17

### Added
- Workflow de CI independente (`.github/workflows/ci.yml`) para validação contínua com Ruff, Mypy e Pytest em commits e pull requests.
- Verificação estática de tipos com **Mypy** nas dependências de desenvolvimento e configuração no `pyproject.toml`.
- Marcador formal `@pytest.mark.integration` no `pyproject.toml` para isolamento de testes de integração com WireMock.

### Changed
- Desacoplamento da esteira de deploy em nuvem (`.github/workflows/deploy.yml`), que passa a operar exclusivamente sob demanda (`workflow_dispatch`), respeitando a efemeridade e o custo zero da infraestrutura GCP.
- Documentação do `README.md` expandida com guia de qualidade de código (Ruff, Mypy, Pytest) e detalhamento da esteira de CI/CD desacoplada.

### Fixed
- **worker**: Tratamento defensivo de retorno `None` no parsing de cabeçalhos OTLP (`OTEL_EXPORTER_OTLP_HEADERS`), prevenindo falhas de desempacotamento de strings.
- **worker**: Importação explícita de `PublisherClient` e `SubscriberClient` diretamente de `google.cloud.pubsub_v1`.
- **app**: Encadeamento explícito de exceções (`from err`) nos disparos de `HTTPException` (404 e 502) no `app/main.py` para preservação do stacktrace original (PEP 3134 / flake8-bugbear B904).
- **viacep**: Tipagem estática de retorno `dict[str, Any]` e validação defensiva de dicionário no cliente HTTP (`isinstance(dados, dict)`).
- Reorganização e ordenação de imports dos módulos OpenTelemetry para o topo dos arquivos conforme a PEP 8 (Ruff E402/I001).

## [0.3.0] - 2026-09-11

### Added
- Instrumentação de profiling contínuo com **Grafana Pyroscope** na API e no Worker (`pyroscope-io`).
- Exportador de logs OTLP com correlação de traces (`traceparent` injetado nos atributos da mensagem do Pub/Sub) para rastreabilidade ponta a ponta.
- Instrumentação automática do FastAPI e HTTPX via OpenTelemetry SDK com exportação para Cloud Trace / OTLP Collector.

## [0.2.0] - 2026-09-09

### Added
- Metadados de serviço para catálogo CNCF Backstage / Port (`catalog-info.yaml`).

### Fixed
- **ci**: Alinhamento de localização do cluster para `us-central1-a` em conformidade com a migração para cluster GKE Standard Zonal.

## [0.1.0] - 2026-08-11

### Added
- API REST BuscaCEP construída em FastAPI com consulta de CEP e retorno JSON.
- Cliente HTTP assíncrono para integração com ViaCEP com suporte a override de URL base.
- Worker assíncrono para consumo e processamento de eventos publicados via Cloud Pub/Sub com Dead Letter Queue (DLQ).
- Suíte de testes unitários com dublês (monkeypatch) para execução 100% offline.
- Suíte de testes de integração com container **WireMock** via Docker simulando latência e cenários de erro do ViaCEP.
- Ambiente local completo via Docker Compose (API + Worker + Emulador Pub/Sub).
- Manifestos Kubernetes (Deployment, Service, HPA, ServiceAccount, PodMonitoring) e pipeline de deploy no GKE com Workload Identity Federation.

### Fixed
- Configuração do `pythonpath` no Pytest para resolução de importação de módulos no CI.
- Aumento do timeout de rollout do Deployment para 5 minutos no pipeline de CD.
- Tratamento de log para throttling do ViaCEP (`{erro: true}`).
