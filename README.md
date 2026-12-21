# LLM Inferencing

Kubernetes / OpenShift setup for serving Hugging Face models with vLLM, plus a FastAPI proxy (`llm-api-server`) that exposes cleaner APIs for clients.

Default GPU model in the manifests: `Qwen/Qwen2.5-3B-Instruct` (16k context; any vLLM-supported model can be configured via env vars).

```text
Client → llm-api-server (:8080) → vLLM (:8000) → configured model
```

## Layout

| Path | Purpose |
| --- | --- |
| `with-cpu/` | CPU ConfigMap + vLLM Deployment/Service |
| `gpu/` | GPU ConfigMap + vLLM Deployment/Service |
| `llm-api-server/` | FastAPI proxy app, Dockerfile, and K8s manifests |
| `ui/` | Simple browser chat client for the API |

## Architecture

1. **ConfigMap** (`llm-runtime-gpu` or `llm-runtime-cpu`) holds model id, context window, dtype, and upstream URL.
2. **vLLM** reads those values and serves an OpenAI-compatible API on port `8000`.
3. **llm-api-server** reads the matching ConfigMap and exposes `/chat`, `/config`, etc. on `8080`.
4. **ui/** loads `/config` so `max_tokens` tracks the configured context window.

## Configuring model & context (ConfigMap)

| Path | ConfigMap name | Used by |
| --- | --- | --- |
| `gpu/llm-runtime-configmap.yaml` | `llm-runtime-gpu` | `gpu/` + API (default) |
| `with-cpu/llm-runtime-configmap.yaml` | `llm-runtime-cpu` | `with-cpu/` (+ retarget API) |

Edit the profile you use, then roll:

```bash
# GPU path (default)
oc apply -f gpu/
oc apply -f llm-api-server/k8s/
oc rollout restart deployment/vllm-gpu-server deployment/llm-api-server
```

Shared keys:

| Key | Purpose |
| --- | --- |
| `MODEL_NAME` | Hugging Face weights id (what vLLM loads) |
| `SERVED_MODEL_NAME` | Public `model` id for API/Cursor (`VLLM_MODEL`); edit this to rename |
| `MAX_MODEL_LEN` | Context window (`--max-model-len` + API/UI default `max_tokens`) |
| `DTYPE` / `MAX_NUM_SEQS` | vLLM engine tuning |
| `GPU_MEMORY_UTILIZATION` | GPU only |
| `VLLM_BASE_URL` | API → vLLM Service URL |
| `VLLM_TIMEOUT` | API upstream timeout (seconds) |

## Deploy (CPU path)

```bash
oc apply -f with-cpu/
# In llm-api-server/k8s/deployment.yaml, point configMapKeyRef name → llm-runtime-cpu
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
| `GET` | `/config` | Runtime config for clients (`model`, `max_model_len`, `vllm_base_url`) |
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
| `max_tokens` | int | `max_model_len` | Optional; defaults to ConfigMap `MAX_MODEL_LEN` |

```bash
curl -s http://localhost:8080/chat \
  -H 'Content-Type: application/json' \
  -d '{
    "message": "Explain Kubernetes in simple terms.",
    "temperature": 0.7,
    "max_tokens": 16384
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
| `max_tokens` | int | `max_model_len` | Optional; defaults to ConfigMap `MAX_MODEL_LEN` |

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

Example response:

```json
{
  "answer": "...",
  "model": "Qwen/Qwen2.5-3B-Instruct",
  "usage": {
    "prompt_tokens": 0,
    "completion_tokens": 0,
    "total_tokens": 0
  }
}
```

`model` in the response reflects the configured `VLLM_MODEL`.

## GPU path

```bash
oc apply -f gpu/
oc apply -f llm-api-server/k8s/
```

`VLLM_BASE_URL` in the GPU ConfigMap already points at `http://vllm-gpu-service:8000`.

## More detail

See [`llm-api-server/README.md`](llm-api-server/README.md) for local Python setup and Docker/Podman run options.
