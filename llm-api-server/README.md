# LLM API Server

FastAPI backend that sits in front of a vLLM OpenAI-compatible server and exposes cleaner custom APIs for clients. The upstream model is configurable via `VLLM_MODEL` (default example: `Qwen/Qwen2.5-3B-Instruct`).

```text
Client → FastAPI Backend (:8080) → vLLM API (:8000) → configured model
```

## Architecture

| Layer | Responsibility |
| --- | --- |
| `app/main.py` | FastAPI app, logging, HTTPX client lifespan |
| `app/api/routes.py` | HTTP endpoints (`/health`, `/models`, `/chat`, `/chat/completions`) |
| `app/services/llm_service.py` | Async HTTPX calls to vLLM + error mapping |
| `app/schemas/chat.py` | Pydantic request/response models |
| `app/core/config.py` | Settings from environment / `.env` |

One shared `httpx.AsyncClient` is created at startup and reused for every request. Timeouts, connection failures, and upstream HTTP errors are mapped to `502` / `504` responses.

## Prerequisites

- Python 3.12 or 3.13 (recommended). Very new interpreters may lack prebuilt wheels.
- A reachable vLLM server exposing `/v1/models` and `/v1/chat/completions`
- For local Mac development: an active OpenShift port-forward

```bash
oc port-forward svc/vllm-service 8000:8000
```

## Local setup

```bash
cd llm-api-server
python3.13 -m venv .venv   # or python3.12
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` if needed:

```env
VLLM_BASE_URL=http://localhost:8000
VLLM_MODEL=Qwen/Qwen2.5-3B-Instruct
API_HOST=0.0.0.0
API_PORT=8080
```

Start the API:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

Or:

```bash
python -m app.main
```

## Configuring vLLM URL, model, and context

| Environment | `VLLM_BASE_URL` example |
| --- | --- |
| Local Mac + `oc port-forward` | `http://localhost:8000` |
| Same OpenShift project as GPU vLLM | `http://vllm-gpu-service:8000` |

| Variable | Purpose |
| --- | --- |
| `VLLM_BASE_URL` | Upstream vLLM base URL |
| `VLLM_MODEL` | Must match ConfigMap `SERVED_MODEL_NAME` (not the HF `MODEL_NAME` path) |
| `MAX_MODEL_LEN` | Context window; default `max_tokens` and validation ceiling |

In Kubernetes these come from ConfigMap `llm-runtime-gpu` (`../gpu/llm-runtime-configmap.yaml`) via `k8s/deployment.yaml` (use `llm-runtime-cpu` / `../with-cpu/` for the CPU path). Locally, set them in `.env`.

`GET /config` returns `{ model, max_model_len, vllm_base_url }` for UIs.

## Chat UI

See the separate [`ui/`](../ui/) folder for a simple browser chat client.

## Test endpoints with curl

Assume the backend listens on `http://localhost:8080`.

### Health

```bash
curl -s http://localhost:8080/health | jq
```

### List models

```bash
curl -s http://localhost:8080/models | jq
```

### Single-turn chat

```bash
curl -s http://localhost:8080/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "message": "Explain Kubernetes in simple terms.",
    "temperature": 0.7,
    "max_tokens": 16384
  }' | jq
```

### Multi-turn chat with history

```bash
curl -s http://localhost:8080/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "messages": [
      {"role": "system", "content": "You are a concise DevOps tutor."},
      {"role": "user", "content": "What is a Kubernetes Pod?"},
      {"role": "assistant", "content": "A Pod is the smallest deployable unit in Kubernetes."},
      {"role": "user", "content": "How does that relate to a Deployment?"}
    ],
    "temperature": 0.7,
    "max_tokens": 16384
  }' | jq
```

## Podman / Docker

Build for OpenShift nodes (`linux/amd64`) with Podman:

```bash
podman build --platform linux/amd64 \
  -t docker.io/rohitratannagar/llm-api-server:latest .
podman push docker.io/rohitratannagar/llm-api-server:latest
```

Run against a local port-forwarded vLLM:

```bash
podman run --rm -p 8080:8080 \
  -e VLLM_BASE_URL=http://host.containers.internal:8000 \
  -e VLLM_MODEL=Qwen/Qwen2.5-3B-Instruct \
  docker.io/rohitratannagar/llm-api-server:latest
```

On Linux, replace `host.containers.internal` with your host IP or use `--network host`. Change `VLLM_MODEL` to match whatever model vLLM is serving.

The image is OpenShift-friendly:

- no fixed non-root `USER` (works with arbitrary UIDs)
- `/app` is group-writable (`g=u`)
- listens on port `8080`

## Kubernetes

```bash
oc apply -f k8s/
```

See `k8s/deployment.yaml` for `VLLM_BASE_URL` and `VLLM_MODEL`.

## Project layout

```text
llm-api-server/
├── app/
│   ├── main.py
│   ├── api/routes.py
│   ├── services/llm_service.py
│   ├── schemas/chat.py
│   └── core/config.py
├── k8s/
│   ├── deployment.yaml
│   └── service.yaml
├── .env.example
├── .gitignore
├── requirements.txt
├── Dockerfile
└── README.md
```
