import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
from threading import Thread
import unittest

from Zoeanimation.control_http import PATH, handle_control
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.tests import test_generation_claim


class GateFixture:
    token = 'fixture-owner-token'

    def authorize(self, *, client_host, host_header, server_port, token, origin):
        return (client_host == '127.0.0.1' and host_header == f'127.0.0.1:{server_port}'
                and origin == '' and secrets.compare_digest(token, self.token))


class ControlHTTPTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp

    def start(self, session):
        gate = GateFixture()
        def respond(handler, status, body):
            data = json.dumps(body).encode()
            handler.send_response(status)
            handler.send_header('Content-Type', 'application/json')
            handler.send_header('Content-Length', str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                handle_control(self, gate, session, respond)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, body, *, token=GateFixture.token, headers=None, path=PATH):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        actual = {'Content-Type':'application/json'}
        if token is not None:
            actual['X-ZoeOS-Owner-Token'] = token
        actual.update(headers or {})
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            connection.request('POST', path, data, actual)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_owner_inspect_and_cancel(self):
        session = JobControlSession(self.queue)
        self.start(session)
        with session.running(self.queue, 'first') as event:
            code, body = self.post({'action':'inspect'})
            self.assertEqual(code, 200)
            attempt = body['result']['jobs'][0]['attempt_id']
            self.assertNotIn(session.owner_credential(), repr(body))
            command = dict(action='cancel',job_id='first',attempt_id=attempt,approved=True)
            code, result = self.post(command)
            self.assertEqual(code, 200)
            self.assertTrue(event.is_set())
            self.assertFalse(result['result']['shutdown_confirmed'])
        self.assertEqual(self.post(command)[0], 400)

    def test_reject_cookie_origin_host_and_wrong_token(self):
        session = JobControlSession(self.queue)
        self.start(session)
        for kwargs in ({'token':None,'headers':{'Cookie':'zoeos_owner='+GateFixture.token}},
                       {'token':'wrong'}, {'headers':{'Origin':'http://evil.invalid'}},
                       {'headers':{'Host':'evil.invalid'}}):
            self.assertEqual(self.post({'action':'inspect'}, **kwargs)[0], 401)

    def test_disabled_session(self):
        self.start(None)
        self.assertEqual(self.post({'action':'inspect'})[0], 503)

    def test_bad_body_and_exact_route(self):
        self.start(JobControlSession(self.queue))
        for body in (b'{"action":"inspect","action":"inspect"}', b'x'*4097, b'[]', b'\xff'):
            self.assertEqual(self.post(body)[0], 400)
        self.assertEqual(self.post({'action':'inspect'}, path=PATH+'?x=1')[0], 404)
        self.assertEqual(self.post({'action':'inspect'}, headers={'Content-Type':'text/plain'})[0], 400)

    def test_priority_through_transport(self):
        self.start(JobControlSession(self.queue))
        command = dict(action='priority',job_id='second',expected_priority=0,new_priority=5,approved=True)
        self.assertEqual(self.post(command)[0], 200)
        self.assertEqual(self.queue.review_schedule([self.budget], self.inventory)['candidate_job_id'], 'second')
        self.assertEqual(self.post(command)[0], 400)
