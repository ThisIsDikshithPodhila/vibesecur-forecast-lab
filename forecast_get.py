"""Read-only HTTP entry point for two synthetic forecasts from the public model."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from service import predict


def make_server(address):
    model = json.loads(Path(__file__).with_name("model.json").read_bytes())

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/forecast":
                self.send_error(404)
                return
            # Separate synthetic last observations for the two public cohorts.
            records = [
                {"id": "criticalForecast", "cohort": "critical", "lastValue": 12},
                {"id": "regularForecast", "cohort": "regular", "lastValue": 24},
            ]
            predictions = predict(model, records)
            fields = {p["id"]: p["value"] for p in predictions}
            body = json.dumps(fields, allow_nan=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer(address, Handler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    with make_server((args.host, args.port)) as server:
        server.serve_forever()
