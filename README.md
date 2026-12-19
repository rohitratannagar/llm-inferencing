# LLM Inferencing

Kubernetes / OpenShift setup for serving Hugging Face models with vLLM, plus a FastAPI proxy (`llm-api-server`) that exposes cleaner APIs for clients.

Default model in the manifests: `Qwen/Qwen3-0.6B` (any vLLM-supported model can be configured via env vars).

```text
Client → llm-api-server (:8080) → vLLM (:8000) → configured model
```

## Layout

| Path | Purpose |
| --- | --- |
| `with-cpu/` | vLLM Deployment + Service for CPU inference |
| `gpu/` | vLLM Deployment + Service for NVIDIA GPU inference |
| `llm-api-server/` | FastAPI proxy app, Dockerfile, and K8s manifests |

## Architecture

1. **vLLM** loads the model and serves an OpenAI-compatible API on port `8000`.
2. **llm-api-server** sits in front of vLLM, validates requests, and returns simplified responses on port `8080`.
3. In-cluster, the proxy talks to CPU vLLM via `http://vllm-service:8000`.

## Configuring the model

The model is **not hard-coded** in app logic. Set the same Hugging Face model id in both places:

| Component | Env var | Manifest |
| --- | --- | --- |
| vLLM (CPU) | `MODEL_NAME` | `with-cpu/vllm-deployment.yaml` |
| API proxy | `VLLM_MODEL` | `llm-api-server/k8s/deployment.yaml` (or `.env` locally) |

Example — switch to another model:

```yaml
# with-cpu/vllm-deployment.yaml
- name: MODEL_NAME
  value: meta-llama/Llama-3.2-1B-Instruct

# llm-api-server/k8s/deployment.yaml
- name: VLLM_MODEL
  value: meta-llama/Llama-3.2-1B-Instruct
```

Then re-apply and restart both deployments. The model must be supported by vLLM and fit available CPU/GPU memory. Tool-calling flags (`hermes`, etc.) may need to match the model family.

## Deploy (CPU path)

```bash
# 1. vLLM on CPU
oc apply -f with-cpu/

# 2. API proxy (image: docker.io/rohitratannagar/llm-api-server:latest)
oc apply -f llm-api-server/k8s/
```

Port-forward the proxy:

```bash
oc port-forward svc/llm-api-server 8080:8080
```

### Build / push the proxy image (Podman)

Build for cluster nodes (`linux/amd64`) from an Apple Silicon Mac:

```bash
cd llm-api-server
podman build --platform linux/amd64 \
  -t docker.io/rohitratannagar/llm-api-server:latest .
podman push docker.io/rohitratannagar/llm-api-server:latest
```

## APIs exposed by `llm-api-server`

Base URL (with port-forward): `http://localhost:8080`

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Liveness check; returns status and configured vLLM URL |
| `GET` | `/models` | Lists models from upstream vLLM |
| `POST` | `/chat` | Single-turn chat (simple `message` → `answer`) |
| `POST` | `/chat/completions` | Multi-turn chat with full message history |

Interactive docs (when the server is running): `http://localhost:8080/docs`

### `GET /health`

```bash
curl -s http://localhost:8080/health | jq
```

Example response:

```json
{
  "status": "ok",
  "vllm_base_url": "http://vllm-service:8000"
}
```

### `GET /models`

```bash
curl -s http://localhost:8080/models | jq
```

Proxies vLLM’s model list (OpenAI-style payload).

### `POST /chat`

Single-turn request.

**Body**

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `message` | string | required | User prompt |
| `temperature` | float | `0.7` | Range `0.0`–`2.0` |
| `max_tokens` | int | `200` | Range `1`–`4096` |

```bash
curl -s http://localhost:8080/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "message": "Explain Kubernetes in simple terms.",
    "temperature": 0.7,
    "max_tokens": 200
  }' | jq
```

Example response:

```json
{
  "answer": "..."
}
```

### `POST /chat/completions`

Multi-turn chat with history.

**Body**

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `messages` | array | required | Items: `{ "role": "system\|user\|assistant", "content": "..." }` |
| `temperature` | float | `0.7` | Range `0.0`–`2.0` |
| `max_tokens` | int | `200` | Range `1`–`4096` |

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
    "max_tokens": 200
  }' | jq
```

Example response:

```json
{
  "answer": "...",
  "model": "Qwen/Qwen3-0.6B",
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

`model` in the response reflects the configured `VLLM_MODEL`.

## GPU path (optional)

Manifests live under `gpu/`. Deploy those instead of (or alongside, with different names) `with-cpu/` when nodes have NVIDIA GPUs. Point `VLLM_BASE_URL` at `http://vllm-gpu-service:8000` if you switch the proxy to GPU vLLM.

## More detail

See [`llm-api-server/README.md`](llm-api-server/README.md) for local Python setup and Docker/Podman run options.
