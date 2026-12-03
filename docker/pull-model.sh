#!/bin/sh
set -eu

ollama serve > /tmp/ollama-build.log 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true' EXIT

attempt=0
until ollama list >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ] || ! kill -0 "$server_pid" 2>/dev/null; then
        cat /tmp/ollama-build.log
        echo "Ollama failed to start during image build." >&2
        exit 1
    fi
    sleep 1
done

ollama pull "$MODEL_NAME"
if [ -n "$MODEL_DIGEST" ]; then
    expected_hash=${MODEL_DIGEST#sha256:}
    # Official library names, with optional namespace and tag.
    case "$MODEL_NAME" in
        *:*) model_path=${MODEL_NAME%:*}; model_tag=${MODEL_NAME##*:} ;;
        *) model_path=$MODEL_NAME; model_tag=latest ;;
    esac
    case "$model_path" in
        */*) ;;
        *) model_path=library/$model_path ;;
    esac
    # Ollama 0.40 stores the original manifest as a v2 symlink. The legacy
    # manifest is a rewritten downgrade anchor and therefore has another hash.
    manifest_path="$OLLAMA_MODELS/manifests-v2/ollama.com/$model_path/$model_tag"
    if [ ! -f "$manifest_path" ]; then
        manifest_path="$OLLAMA_MODELS/manifests/registry.ollama.ai/$model_path/$model_tag"
    fi
    actual_hash=$(sha256sum "$manifest_path" | cut -d ' ' -f 1)
    if [ "$actual_hash" != "$expected_hash" ]; then
        ollama list
        echo "Model manifest digest mismatch: expected $MODEL_DIGEST. Check MODEL_NAME and MODEL_DIGEST." >&2
        exit 1
    fi
fi
ollama show "$MODEL_NAME" > /opt/model-info.txt
