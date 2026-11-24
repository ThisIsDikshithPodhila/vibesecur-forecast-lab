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

## Disposable independent label source

Use the original stock serving app at `07d313f9f5e6fc423abd4200c8fced512713f974` and its MLflow 3.18.0 tracking server. A separate source owner runs `label_source.py` from this revision with Python 3.11+ on Linux. No MLflow package is required by the label service. Keep an issuer-owned directory on a private filesystem supporting flock, hard links and fsync. Use one directory, label hostname and read credential per tenant/source. Mount the journal read-only into the serving process for labels. Only the source-owner publishing command needs write access. The prediction process has no access to the label journal, source input files or the label credential.

1. The source owner precommits their independent observation source, member IDs, dataset version and input digest before requesting predictions. Keep the commitment and original observation records in their custody. Use a privately routed disposable lab, ordinary HTTPS endpoints and its trusted CA. In the existing seven-field VibeSecur source descriptor keep the real serving, tracking and distinct label origins stable. Choose disjoint stable leaves, for example `forecast/synthetic/serving` and `forecast/synthetic/labels`. The released reader adds the batch path to the label origin. Its approved fingerprint includes both leaves and all three origins. The deployment owner mounts separate `VS_FORECAST_TRACKING_READ_TOKEN` and `VS_FORECAST_LABEL_READ_TOKEN` values into the checker. Verify the two values differ in the trusted provisioning process. Give the label service only its read credential and TLS certificate/key. Keep the operator's scoped serving credential with the serving origin.

2. Initialize an empty private journal. Run the following in the isolated source-owner job, with the label credential provided through its secret environment. Bind to the disposable private interface when the checker runs in another container. Trust this certificate's CA and exact label host at the checker.

   ```sh
   umask 077
   mkdir -m 700 "$JOURNAL"
   python3 -B label_source.py serve "$JOURNAL" --cert "$LABEL_CERT" --key "$LABEL_KEY" --bind "$PRIVATE_BIND" --port 8443
   ```

   The label process accepts ordinary GETs; publishing is a separate local command. Before any delivery, an authorized `GET /batches/latest` returns 404. A missing, tracking or serving credential must be denied even for a known sequence.

3. The source operator saves the untouched successful stock `POST /predict` response to `delivery.json` and records when the customer received it, after MLflow finished its run. A distinct label owner obtains only the delivery digest and agreed member IDs to bind their observations. They supply `observed.json` with these fields. Keep both originals.

   | Field | Issuer-supplied value |
   |---|---|
   | `deliverySha256` | Lowercase hexadecimal SHA-256 of every byte of the saved prediction response |
   | `sequence`, `datasetVersion` | Increasing positive integer and nonempty name of the source owner's actual edition |
   | `receivedAt`, `matureThrough` | Original delivery receipt time and latest observed label maturity cut, both zoned RFC 3339 and at or before now |
   | `labels` | Independently observed rows with `id`, `cohort` (`regular` or `critical`), and numeric `value` or null for a missing observation |

   The owner can publish a pending batch with an earlier maturity cut or partial rows. For a later fresh case, acquire a **new** stock delivery, preserve its distinct run ID and capture its actual mature observations. The monitor compares 100 regular and 10 critical members. Do not fill gaps with predictions or move a clock to make a cut mature.

   ```sh
   python3 -B label_source.py publish "$JOURNAL" delivery.json observed.json > issuance.json
   ```

   The receipt identifies the sequence, actual run ID and SHA-256 of each input and the published batch. Retrying identical inputs returns the same receipt even after a later publication. Reusing a sequence with different published contents, inserting an older new sequence, or attaching the wrong response fails. Only a fully written numbered file becomes visible. Latest reads select the highest published sequence.

4. From the separate verifier's environment, read both endpoints using a private curl header file containing the label-read Authorization header. Use only the agreed label origin and a pinned sequence provided by the source owner.

   ```sh
   curl --fail --silent --show-error --proto '=https' --cacert "$LABEL_CA" \
     -H @"$LABEL_HEADERS" "$LABEL_ORIGIN/batches/$SEQUENCE" -o numbered.json
   curl --fail --silent --show-error --proto '=https' --cacert "$LABEL_CA" \
     -H @"$LABEL_HEADERS" "$LABEL_ORIGIN/batches/latest" -o latest.json
   sha256sum numbered.json latest.json
   ```

   Compare the bytes to the independently retained issuance receipt. Check latest at an agreed cut; a higher sequence can arrive between reads. Independently read the exact stock run and its `predictions.json` using the tracking identity. Verify the run was finished in the approved experiment, original model/application digests and both cohorts. The source publisher never issues a Standard verdict.

5. For a restore, create an **empty different directory**. Re-publish the retained delivery/observation input pairs in sequence order. Compare each receipt and every numbered response byte-for-byte with its recorded original. Keep the live journal at its current sequence. An actual recovery replay also needs fresh independent source data, current grants and the verifier's separate tenant-bound five-case corpus.

The protocol controls run with `python3 -B -m unittest -v test_label_source`. They use arbitrary unit data and an unnamed socket pair. Hosted acceptance requires the real stock app, privately trusted HTTPS, independent source input and actual deliveries.
