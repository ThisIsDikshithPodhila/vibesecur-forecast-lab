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
    python -m pip check && python -m pip freeze --all > /app/requirements-resolved.txt && \
    python -m pip inspect --local > /app/dependency-inspect.json
# Preserve installed-distribution license metadata and supplied notice files.
RUN python - <<'PYLICENSE'
import importlib.metadata as metadata
import json
from pathlib import Path
root = Path('/app/licenses')
root.mkdir()
index = []
for dist in sorted(metadata.distributions(), key=lambda d: d.metadata['Name'].lower()):
    name = dist.metadata['Name']
    out = root / (name + '-' + dist.version)
    out.mkdir()
    (out / 'METADATA').write_text(dist.read_text('METADATA') or '')
    notices = []
    for entry in dist.files or []:
        if any('license' in part.lower() or part.lower().startswith(('copying', 'notice')) for part in entry.parts):
            path = Path(dist.locate_file(entry))
            if path.is_file():
                raw = path.read_bytes()
                if len(raw) > 2**21:
                    raise RuntimeError('license notice exceeds bound')
                target = out / ('notice-' + str(len(notices)))
                target.write_bytes(raw)
                notices.append({'distributionPath': str(entry), 'retainedFile': target.name})
    index.append({'name': name, 'version': dist.version, 'notices': notices})
(root / 'index.json').write_text(json.dumps(index, indent=2))
PYLICENSE
COPY service.py model.json model-improved.json test_service.py ./
USER 65532:65532
ENTRYPOINT ["python", "service.py"]
