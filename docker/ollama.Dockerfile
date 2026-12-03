FROM ollama/ollama:0.40.19@sha256:7e8c7ba387b11b09dcce1eff1118b1ab433564ed263434a7730c209f2ee346f4

ARG MODEL_NAME=qwen3:1.7b-q4_K_M
ARG MODEL_DIGEST=sha256:8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7
ENV OLLAMA_HOST=0.0.0.0:11434 \
    OLLAMA_MODELS=/opt/models \
    OLLAMA_NUM_PARALLEL=1 \
    OLLAMA_MAX_LOADED_MODELS=1 \
    MODEL_NAME=${MODEL_NAME}

COPY docker/pull-model.sh /usr/local/bin/pull-model.sh
# Cache downloads across rebuilds, then copy weights into the distributable layer.
RUN --mount=type=cache,id=incertitude-${MODEL_NAME},target=/var/cache/ollama-models,sharing=locked \
    OLLAMA_MODELS=/var/cache/ollama-models sh /usr/local/bin/pull-model.sh && \
    mkdir -p /opt/models && cp -a /var/cache/ollama-models/. /opt/models/

EXPOSE 11434
ENTRYPOINT ["/bin/ollama"]
CMD ["serve"]
