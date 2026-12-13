"""Explicitly attached, native-only loopback job controls; no job launch."""
import json
import socket

from .job_control import JobControlSession

PATH = '/api/animation/jobs/control'
MAX_BODY = 32768


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate field')
        result[key] = value
    return result


def handle_control(handler, gate, session, respond):
    """Serve a single exact POST route, using the existing owner token header.

    Trusted host must attach the same session used by its generation dispatcher.
    The internal session credential never crosses HTTP. No cookies or browser
    origins grant access. No user-supplied journal paths or process IDs.
    """
    handler.close_connection = True
    if handler.path != PATH or handler.command != 'POST':
        return respond(handler, 404, {'ok': False, 'error': 'not_found'})
    headers = handler.headers
    tokens = headers.get_all('X-ZoeOS-Owner-Token', [])
    hosts = headers.get_all('Host', [])
    port = int(handler.server.server_port)
    if (handler.client_address[0] != '127.0.0.1' or hosts != [f'127.0.0.1:{port}']
            or len(tokens) != 1 or not tokens[0].isascii() or headers.get_all('Origin')
            or not gate.authorize(client_host='127.0.0.1', host_header=hosts[0],
                                  server_port=port, token=tokens[0], origin='')):
        return respond(handler, 401, {'ok': False, 'error': 'owner_session_required'})
    if not isinstance(session, JobControlSession):
        return respond(handler, 503, {'ok': False, 'error': 'job_control_unavailable'})
    lengths = headers.get_all('Content-Length', [])
    if (headers.get_all('Transfer-Encoding') or len(lengths) != 1
            or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 5
            or not 1 <= int(lengths[0]) <= MAX_BODY
            or headers.get_all('Content-Type', []) != ['application/json']):
        return respond(handler, 400, {'ok': False, 'error': 'invalid_request'})
    try:
        handler.connection.settimeout(2)
        raw = handler.rfile.read(int(lengths[0]))
        if len(raw) != int(lengths[0]):
            raise ValueError('Incomplete request')
        command = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object)
        result = session.request(session.owner_credential(), command)
    except (ValueError, TypeError, PermissionError, UnicodeError, RecursionError):
        return respond(handler, 400, {'ok': False, 'error': 'command_rejected'})
    except (socket.timeout, OSError):
        return respond(handler, 503, {'ok': False, 'error': 'control_unavailable'})
    except Exception:
        return respond(handler, 500, {'ok': False, 'error': 'control_failed'})
    return respond(handler, 200, {'ok': True, 'result': result})
