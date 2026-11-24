"""Public protocol controls. Values are arbitrary test inputs, never acceptance labels."""
import hashlib
import json
import socket
import tempfile
import unittest
from pathlib import Path

import label_source as source


class SourceTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.delivery = self.directory / 'delivered.json'
        self.observed = self.directory / 'observed.json'
        self.store = self.directory / 'journal'
        self.store.mkdir()
        self.deliver('1', 8)
        self.observation(1, [], '2026-01-02T10:00:00Z')

    def deliver(self, run, value):
        self.delivery.write_text(json.dumps({
            'runId': run * 32, 'modelVersion': 'a' * 64, 'applicationVersion': 'b' * 64,
            'predictions': [{'id': 'a', 'cohort': 'critical', 'value': value}]}))

    def observation(self, sequence, labels, mature):
        self.observed.write_text(json.dumps({
            'deliverySha256': hashlib.sha256(self.delivery.read_bytes()).hexdigest(),
            'datasetVersion': 'source-owner/test', 'sequence': sequence,
            'receivedAt': '2026-01-02T11:00:00Z', 'matureThrough': mature, 'labels': labels}))

    def publish(self):
        return source.publish(self.store, self.delivery, self.observed)

    def get(self, path, token='labels-only', method='GET'):
        # The real handler receives HTTP bytes on an unnamed socket pair, without a host listener.
        reader, server = socket.socketpair()
        with reader, server:
            reader.settimeout(2)
            reader.sendall(f'{method} {path} HTTP/1.0\r\nAuthorization: Bearer {token}\r\n\r\n'.encode())
            reader.shutdown(socket.SHUT_WR)
            source.handler(self.store, b'Bearer labels-only')(server, ('fixture', 0), None)
            server.shutdown(socket.SHUT_WR)
            response = reader.makefile('rb')
            with response:
                headers, body = response.read().split(b'\r\n\r\n', 1)
        return int(headers.split()[1]), body

    def test_ordinary_reads_and_restore(self):
        self.assertEqual(404, self.get('/batches/latest')[0])
        first_receipt = self.publish()
        pending_delivery = self.delivery.read_bytes()
        pending_observations = self.observed.read_bytes()
        first = self.get('/batches/1')
        self.assertEqual(200, first[0])
        self.assertEqual([], json.loads(first[1])['labels'])
        self.assertEqual(first, self.get('/batches/latest'))

        self.deliver('2', 17)
        rows = [{'id': 'a', 'cohort': 'critical', 'value': 93}]
        self.observation(2, rows, '2026-01-03T12:00:00Z')
        receipt = self.publish()
        second = self.get('/batches/2')
        self.assertEqual(second, self.get('/batches/latest'))
        self.assertEqual(receipt, {
            'sequence': 2, 'runId': '2' * 32,
            'deliverySha256': hashlib.sha256(self.delivery.read_bytes()).hexdigest(),
            'observationSha256': hashlib.sha256(self.observed.read_bytes()).hexdigest(),
            'batchSha256': hashlib.sha256(second[1]).hexdigest()})
        fresh = json.loads(second[1])
        self.assertEqual(rows, fresh['labels'])
        self.assertEqual(json.loads(self.delivery.read_bytes()), fresh['delivery'])
        self.assertEqual(first, self.get('/batches/1'))
        self.publish()  # lost acknowledgement, identical retry
        self.assertEqual(second, self.get('/batches/latest'))

        fresh_delivery = self.delivery.read_bytes()
        fresh_observations = self.observed.read_bytes()
        self.delivery.write_bytes(pending_delivery)
        self.observed.write_bytes(pending_observations)
        self.assertEqual(first_receipt, self.publish())
        self.assertEqual(second, self.get('/batches/latest'))

        self.store = self.directory / 'restored'
        self.store.mkdir()
        self.assertEqual(first_receipt, self.publish())
        self.delivery.write_bytes(fresh_delivery)
        self.observed.write_bytes(fresh_observations)
        self.assertEqual(receipt, self.publish())
        self.assertEqual(first, self.get('/batches/1'))
        self.assertEqual(second, self.get('/batches/latest'))
        self.assertEqual(403, self.get('/batches/2', 'serving-only')[0])
        self.assertEqual(403, self.get('/batches/latest', '')[0])
        self.assertNotEqual(200, self.get('/batches/2', method='POST')[0])
        for path in ['/batches/02', '/batches/', '/batches/0', '/batches/../2', '/batches/1?q=2']:
            self.assertEqual(404, self.get(path)[0])

    def test_one_publication_wins_conflicting_writers(self):
        from concurrent.futures import ThreadPoolExecutor

        first = self.directory / 'first.json'
        first.write_bytes(self.observed.read_bytes())
        self.observation(1, [], '2026-01-02T10:00:01Z')

        def attempt(obs):
            try:
                return source.publish(self.store, self.delivery, obs)
            except ValueError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            winners = [r for r in pool.map(attempt, (first, self.observed)) if r]
        self.assertEqual(1, len(winners))
        self.assertEqual(winners[0]['batchSha256'], hashlib.sha256(self.get('/batches/latest')[1]).hexdigest())

    def test_conflict_out_of_order_and_mismatched_delivery_preserve_original(self):
        self.observation(7, [], '2026-01-01T00:00:00Z')
        self.publish()
        first = self.get('/batches/latest')
        for n in (6, 7):
            self.observation(n, [], '2026-01-02T02:00:00Z')
            with self.assertRaises(ValueError):
                self.publish()
        self.observation(8, [], '2026-01-03T02:00:00Z')
        self.deliver('3', 1)
        with self.assertRaises(ValueError):
            self.publish()
        self.assertEqual(first, self.get('/batches/latest'))
        self.assertEqual(404, self.get('/batches/8')[0])


if __name__ == '__main__':
    unittest.main()
