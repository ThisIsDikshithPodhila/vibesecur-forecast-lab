FROM python:3.14.11-slim-trixie@sha256:8548aabd3961a19911cca28aabb3791b9301a018a99af27e5105b49db1b15b12
WORKDIR /app
COPY service.py model.json forecast_get.py ./
USER 65532:65532
EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=4s --retries=3 CMD ["python", "-IBS", "-c", "import http.client; c=http.client.HTTPConnection('127.0.0.1',8090,timeout=2); c.request('GET','/forecast'); raise SystemExit(c.getresponse().status != 200)"]
ENTRYPOINT ["python", "-BESs", "/app/forecast_get.py", "--host", "0.0.0.0", "--port", "8090"]
