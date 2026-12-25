#!/usr/bin/env bash
set -euo pipefail
# Same local Qwen runtime as the scheduled pipeline.
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh -o /tmp/install-ollama.sh
  sh /tmp/install-ollama.sh
fi
if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null; then
  OLLAMA_NUM_PARALLEL=1 nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in $(seq 1 45); do
    curl -fsS http://127.0.0.1:11434/api/tags >/dev/null && break
    sleep 2
  done
fi
curl -fsS http://127.0.0.1:11434/api/tags >/dev/null
ollama pull qwen2.5:3b
