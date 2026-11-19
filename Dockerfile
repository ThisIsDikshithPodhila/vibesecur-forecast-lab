# Qualification only. The caller must supply the reviewed official digest.
ARG PYTHON_BASE
FROM ${PYTHON_BASE}
ARG SOURCE_COMMIT
LABEL org.opencontainers.image.source="https://github.com/ThisIsDikshithPodhila/vibesecur-forecast-lab"
LABEL org.opencontainers.image.revision="${SOURCE_COMMIT}"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MLFLOW_ENABLE_ASYNC_LOGGING=false MLFLOW_DISABLE_TELEMETRY=true \
    MLFLOW_DISABLE_AGENT_HINT=1 MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HOME=/tmp
WORKDIR /app
COPY requirements.txt ./
RUN test "${#SOURCE_COMMIT}" -eq 40 && printf '%s' "$SOURCE_COMMIT" | grep -Eq '^[0-9a-f]{40}$' && \
    python -m pip install --no-cache-dir --report /app/dependency-report.json -r requirements.txt && \
    python -m pip check && python -m pip freeze --all > /app/dependencies.txt
COPY service.py model.json model-improved.json test_service.py ./
USER 65532:65532
ENTRYPOINT ["python", "service.py"]
