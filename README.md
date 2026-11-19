# MLflow forecasting qualification application

This separate public lab application serves normal feature-to-prediction requests and records the actual model-file SHA-256, prediction count and prediction artifact in **MLflow 3.18.0**. It contains no VibeSecur oracle, expected labels or acceptance answers. The small last-value-plus-cohort-bias model is deliberately inspectable; this is a protocol and assurance qualification workload, not a claim of forecasting accuracy on real customer data.

Install `requirements.txt` in an isolated environment, run a local MLflow tracking server, then:

```
python service.py --tracking-uri http://127.0.0.1:5018 --model model.json --port 8089
python -m unittest discover
```

`POST /predict` accepts `{ "records": [{ "id": "sample-1", "cohort": "regular", "lastValue": 10 }] }`. The response contains `modelVersion`, `runId` and `predictions`. Duplicate IDs, missing model cohorts and nonfinite values fail validation. An MLflow logging failure returns 503 instead of claiming durable provenance. The server binds only to loopback and is a local qualification application, without a production authentication layer.

The supplied `model.json` intentionally produces a critical-cohort bias of 8 while regular predictions improve from the public baseline error of 3 to zero. The alternate `model-improved.json` has zero bias for both cohorts. These are public model controls, not an autonomous product repair demonstration.

From the main VibeSecur repository:

```
go run ./cmd/testkit run --scenario forecast/service --seed 7 --forecast http://127.0.0.1:8089 --mlflow http://127.0.0.1:5018
```

The verifier owns the public frozen input/label population and checks MLflow through a separately configured URL. The default model should breach critical-cohort quality while passing provenance, prediction coverage and label completeness. The improved model should meet all four. Both are public qualification evidence, never blind cases.
