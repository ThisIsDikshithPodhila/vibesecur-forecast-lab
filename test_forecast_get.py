"""Public adapter contract, with no tracking server or external service."""

import json
import math
import unittest
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

from forecast_get import make_server
from service import predict


def request(method, path):
    with make_server(("127.0.0.1", 0)) as server:
        server.timeout = 2
        thread = Thread(target=server.handle_request)
        thread.start()
        client = HTTPConnection(*server.server_address, timeout=2)
        try:
            client.request(method, path)
            response = client.getresponse()
            return response.status, response.headers, response.read()
        finally:
            client.close()
            thread.join()


def test_get_forecast():
    status, headers, body = request("GET", "/forecast")
    assert status == 200
    assert headers.get_content_type() == "application/json"
    assert headers["Cache-Control"] == "no-store"
    assert len(body) == int(headers["Content-Length"]) <= 65536
    fields = json.loads(body)
    assert set(fields) == {"criticalForecast", "regularForecast"}
    assert all(type(v) in (int, float) and math.isfinite(v) for v in fields.values())
    model = json.loads(Path(__file__).with_name("model.json").read_bytes())
    for cohort, last_value in (("critical", 12), ("regular", 24)):
        record = {"id": "example", "cohort": cohort, "lastValue": last_value}
        assert fields[cohort + "Forecast"] == predict(model, [record])[0]["value"]


def test_read_only_route():
    assert request("GET", "/forecast?lastValue=999")[0] == 404
    assert request("GET", "/predict")[0] == 404
    assert request("POST", "/predict")[0] in (405, 501)


# Keep one pytest module suite while supporting the lab's stdlib discovery.
def load_tests(loader, suite, pattern):
    suite.addTest(unittest.FunctionTestCase(test_get_forecast))
    suite.addTest(unittest.FunctionTestCase(test_read_only_route))
    return suite
