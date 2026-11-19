"""Public forecasting qualification application; no TestKit oracle or labels."""
import argparse
import hashlib
import json
import math
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def predict(model, records):
    if not isinstance(records, list) or not 0 < len(records) <= 10000:
        raise ValueError('1 to 10000 records required')
    seen, result = set(), []
    for row in records:
        identity, cohort = row['id'], row['cohort']
        if not isinstance(identity, str) or not identity or identity in seen:
            raise ValueError('unique nonempty record IDs required')
        seen.add(identity)
        value = float(row['lastValue']) + float(model['bias'][cohort])
        if not math.isfinite(value):
            raise ValueError('finite prediction required')
        result.append({'id': identity, 'cohort': cohort, 'value': value})
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tracking-uri', required=True)
    parser.add_argument('--model', default='model.json')
    parser.add_argument('--port', type=int, default=8089)
    args = parser.parse_args()
    import mlflow
    from mlflow import MlflowClient
    from mlflow.entities import Metric, Param
    if mlflow.__version__ != '3.18.0':
        raise RuntimeError('MLflow 3.18.0 required')
    raw = Path(args.model).read_bytes()
    model, version = json.loads(raw), hashlib.sha256(raw).hexdigest()
    application_version = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    client = MlflowClient(tracking_uri=args.tracking_uri)
    experiment = client.get_experiment_by_name('vibesecur-forecast-lab')
    experiment_id = experiment.experiment_id if experiment else client.create_experiment('vibesecur-forecast-lab')

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != '/predict':
                self.send_error(404)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if length <= 0 or length > 2**20:
                    raise ValueError('bounded request body required')
                body = json.loads(self.rfile.read(length))
                output = predict(model, body['records'])
            except (ValueError, KeyError, TypeError) as error:
                self.send_error(400, str(error))
                return
            try:
                run = client.create_run(experiment_id)
                run_id = run.info.run_id
                client.log_batch(run_id, metrics=[Metric('prediction_count', len(output), int(time.time()*1000), 0)], params=[Param('model_version',version), Param('application_version',application_version)])
                client.log_dict(run_id, {'modelVersion':version,'predictions':output}, 'predictions.json')
                client.set_terminated(run_id)
                payload = json.dumps({'applicationVersion':application_version,'modelVersion':version,'runId':run_id,'predictions':output}, allow_nan=False).encode()
            except Exception:
                self.send_error(503, 'MLflow evidence recording failed')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()

if __name__ == '__main__':
    main()
