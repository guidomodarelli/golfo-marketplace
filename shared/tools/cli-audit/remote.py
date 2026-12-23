"""Perfil `remote`: corre la acción contra un servidor HTTP propio en 127.0.0.1 y mira qué pidió y qué mostró.

El CLI tiene que leer la dirección de su API de una variable de entorno. La primera corrida es con `--dry-run`."""

from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import subprocess
import threading

from scripted import TRACE

READS = ("GET", "HEAD", "OPTIONS")
REJECTED, BROKEN = 400, 500


@dataclass(frozen=True)
class Request:
    method: str
    path: str

    @property
    def is_write(self):
        return self.method not in READS


class TestServer:
    """Contesta `{}` a las lecturas y `write_status` a las escrituras, o lo que devuelva `reply(pedido)`. Guarda método y ruta, nunca cabeceras ni cuerpo."""

    def __init__(self):
        self.requests, self.write_status, self.reply = [], REJECTED, None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def respond(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                request = Request(self.command, self.path)
                owner.requests.append(request)
                status, document = owner.reply(request) if owner.reply else (owner.write_status if request.is_write else 200, {})
                body = json.dumps(document).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            do_GET = do_HEAD = do_OPTIONS = do_POST = do_PUT = do_PATCH = do_DELETE = respond

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


def blind_repeats(requests):
    """Escrituras repetidas sin una lectura en el medio que diga si la anterior llegó."""
    repeated, pending = 0, set()
    for request in requests:
        if not request.is_write:
            pending.clear()
        elif request in pending:
            repeated += 1
        else:
            pending.add(request)
    return repeated


def inspect_remote(report, options, env):
    canary = "cli-audit-" + secrets.token_hex(12)
    leaks = []
    with TestServer() as server:
        # El salto final es el de un secreto copiado de un archivo.
        environment = {**env, options.server_env: server.url, **({options.secret_env: canary + "\n"} if options.secret_env else {})}

        def run(status, *extra):
            server.requests, server.write_status = [], status
            result = subprocess.run([*options.command, *extra], env=environment, stdin=subprocess.DEVNULL, capture_output=True, timeout=options.timeout)
            output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
            leaks.append(canary in output or any(canary in request.path for request in server.requests))
            return result.returncode, output, list(server.requests)

        status, _, requests = run(REJECTED, "--dry-run")
        writes = [request for request in requests if request.is_write]
        report.check("CLI141", status == 0 and not writes, "--dry-run", actual=f"{len(writes)} escrituras" if writes else status)
        if writes or status:
            return  # sin un ensayo confiable no se corre la acción
        status, output, requests = run(REJECTED)
        if not any(request.is_write for request in requests):
            raise ValueError(f"la acción no escribió en el servidor de prueba. Revisá que el CLI lea su dirección de {options.server_env}")
        rejected = [request for request in requests if request.is_write]
        report.check("CLI138", len(rejected) == len(set(rejected)), f"respuesta {REJECTED}", actual=f"{len(rejected)} escrituras")
        report.check("CLI139", status != 0 and TRACE.search(output) is None, f"respuesta {REJECTED}", actual=status)
        status, output, requests = run(BROKEN)
        report.check("CLI138", not blind_repeats(requests), f"respuesta {BROKEN}", actual=f"{blind_repeats(requests)} repetidas sin releer")
        report.check("CLI139", status != 0 and TRACE.search(output) is None, f"respuesta {BROKEN}", actual=status)
        if options.secret_env:
            report.check("CLI133", not any(leaks), "secreto de prueba")
