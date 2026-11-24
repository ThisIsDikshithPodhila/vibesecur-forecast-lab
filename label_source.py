"""Disposable source-owner journal for the released forecast batch reader (Python 3.11+)."""
import argparse
import fcntl
import hashlib
import hmac
import json
import math
import os
import re
import ssl
import tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BYTES = 192 * 1024
SEQUENCE = re.compile(r'[1-9][0-9]{0,19}')
MAX_SEQUENCE = 2**64 - 1


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def distinct_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate JSON field')
    return obj


def load_input(path):
    with path.open('rb') as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('input exceeds the released batch limit')
    return json.loads(raw, object_pairs_hook=distinct_fields), sha(raw)


def check_rows(rows, allow_unknown):
    if not isinstance(rows, list) or len(rows) > 110:
        raise ValueError('expected at most 110 rows')
    for row in rows:
        if (not isinstance(row, dict) or row.keys() != {'id', 'cohort', 'value'} or
                not isinstance(row['id'], str) or not 0 < len(row['id'].encode()) <= 256 or
                row['cohort'] not in ('regular', 'critical')):
            raise ValueError('invalid forecast row')
        value = row['value']
        if allow_unknown and value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('a reported value must be finite')


def latest(directory):
    return max((int(p.name) for p in directory.iterdir() if SEQUENCE.fullmatch(p.name)
                and int(p.name) <= MAX_SEQUENCE), default=0)


def publish(directory, delivery_file, observation_file):
    delivery, delivered_sha = load_input(delivery_file)
    observed, observed_sha = load_input(observation_file)
    if not isinstance(observed, dict) or observed.keys() != {
        'deliverySha256', 'sequence', 'datasetVersion', 'receivedAt', 'matureThrough', 'labels'
    } or observed['deliverySha256'] != delivered_sha:
        raise ValueError('source observations must bind the exact delivered response')
    if not isinstance(delivery, dict) or delivery.keys() != {'runId', 'modelVersion', 'applicationVersion', 'predictions'}:
        raise ValueError('expected a stock prediction response')
    for key, size in (('runId', 32), ('modelVersion', 64), ('applicationVersion', 64)):
        value = delivery[key]
        if not isinstance(value, str) or len(value) != size or not re.fullmatch('[0-9a-f]+', value):
            raise ValueError('invalid stock delivery identifier')
    check_rows(delivery['predictions'], False)
    check_rows(observed['labels'], True)
    seq = observed['sequence']
    version = observed['datasetVersion']
    if type(seq) is not int or not 0 < seq <= MAX_SEQUENCE or not isinstance(version, str) or not 0 < len(version.encode()) <= 256:
        raise ValueError('invalid source version or sequence')
    for key in ('receivedAt', 'matureThrough'):
        value = observed[key]
        if not isinstance(value, str) or not re.fullmatch(
            r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|[+-]\d\d:\d\d)', value
        ) or datetime.fromisoformat(value) > datetime.now(timezone.utc):
            raise ValueError('use the observed RFC 3339 cut at or before now')
    del observed['deliverySha256']
    raw = json.dumps(dict(observed, delivery=delivery), sort_keys=True, allow_nan=False,
                     separators=(',', ':')).encode()
    if len(raw) > MAX_BYTES:
        raise ValueError('batch exceeds the released reader limit')
    journal = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(journal, fcntl.LOCK_EX)
        target = directory / str(seq)
        if target.exists():
            if target.read_bytes() != raw:
                raise ValueError('sequence already has different contents')
        else:
            if seq <= latest(directory):
                raise ValueError('new sequence must advance the journal')
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as pending:
                try:
                    pending.write(raw)
                    pending.flush()
                    os.fsync(pending.fileno())
                    os.link(pending.name, target)
                finally:
                    os.unlink(pending.name)
        os.fsync(journal)
    finally:
        os.close(journal)
    return dict(sequence=seq, runId=delivery['runId'], batchSha256=sha(raw),
                deliverySha256=delivered_sha, observationSha256=observed_sha)


def handler(directory, expected_header):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            headers = self.headers.get_all('Authorization', [])
            if len(headers) != 1 or not hmac.compare_digest(headers[0].encode('latin1'), expected_header):
                self.send_error(403)
                return
            match = re.fullmatch(r'/batches/(latest|[1-9][0-9]{0,19})', self.path)
            if match:
                key = match[1]
                seq = latest(directory) if key == 'latest' else int(key)
                if 0 < seq <= MAX_SEQUENCE:
                    try:
                        raw = (directory / str(seq)).read_bytes()
                    except FileNotFoundError:
                        pass
                    else:
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Cache-Control', 'no-store')
                        self.send_header('Content-Length', str(len(raw)))
                        self.end_headers()
                        self.wfile.write(raw)
                        return
            self.send_error(404)

        def log_message(self, *_):
            pass  # The label owner retains custody of request paths and credentials.

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    pub = sub.add_parser('publish')
    pub.add_argument('directory', type=Path)
    pub.add_argument('delivery', type=Path)
    pub.add_argument('observations', type=Path)
    srv = sub.add_parser('serve')
    srv.add_argument('directory', type=Path)
    srv.add_argument('--cert', required=True)
    srv.add_argument('--key', required=True)
    srv.add_argument('--bind', default='127.0.0.1')
    srv.add_argument('--port', type=int, default=8443)
    args = parser.parse_args()
    if args.command == 'publish':
        print(json.dumps(publish(args.directory, args.delivery, args.observations), sort_keys=True))
        return
    token = os.environ.get('VS_FORECAST_LABEL_READ_TOKEN', '')
    if not args.directory.is_dir() or not re.fullmatch('[!-~]{1,8192}', token):
        parser.error('supply an existing label journal and its label-read credential')
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(args.cert, args.key)
    with ThreadingHTTPServer((args.bind, args.port), handler(args.directory, b'Bearer ' + token.encode('ascii'))) as server:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
