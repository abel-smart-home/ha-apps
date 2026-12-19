"""Small Home Assistant Ingress interface; all write actions use POST."""
from __future__ import annotations

import html
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import operations as ops
import preferences
import transaction

CSRF = secrets.token_urlsafe(32)
PENDING = {}
TTL = 600
MIGRATION = None


def escape(value):
    return html.escape(str(value), quote=True)


def form(fields, label, *, link=False):
    hidden = "".join(f'<input type="hidden" name="{escape(k)}" value="{escape(v)}">' for k, v in fields.items())
    button_class = ' class="link"' if link else ''
    return f'<form method="post" action="./">{hidden}<input type="hidden" name="csrf" value="{CSRF}"><button{button_class}>{escape(label)}</button></form>'


def page(content, return_token=None):
    navigation = form({"action": "cancel", "token": return_token}, "Volver a los componentes", link=True) if return_token else '<a href="./">Volver a los componentes</a>'
    return f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Smart Home UI Manager</title><style>
body{{font:16px system-ui,sans-serif;line-height:1.5;margin:0 auto;padding:24px;max-width:1050px;color:#172332;background:#f6f8fa}}
h1{{font-size:1.65rem;margin:0}}h2{{font-size:1.2rem}}section{{background:white;border:1px solid #d9e0e6;border-radius:10px;padding:16px;margin:16px 0}}
button{{font:inherit;background:#137c9d;color:white;border:0;border-radius:6px;padding:8px 14px;cursor:pointer;margin:4px 0}}
a{{color:#075e83}}button.link{{background:none;color:#075e83;padding:0;text-decoration:underline;border:0}}form{{display:inline-block;margin-right:8px}}dl{{display:grid;grid-template-columns:minmax(130px,1fr) 3fr;gap:6px;margin:12px 0}}dd{{margin:0;overflow-wrap:anywhere}}dt{{font-weight:600}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#edf2f5;padding:12px}}select,input{{font:inherit;padding:6px;max-width:100%}}
</style><header><h1>Smart Home UI Manager</h1><p>1.4.1-alpha.1</p>{navigation}</header>{content}</html>"""


def details(data):
    return "<dl>" + "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in data.items()) + "</dl>"


def home():
    parts = ["<p>Selecciona una operación. Iniciar o reiniciar la aplicación solo abre esta pantalla.</p>",
             "<p>Los componentes están en /config. Si utilizas HACS, evita operaciones simultáneas sobre la misma copia.</p>"]
    if MIGRATION and MIGRATION[0] == "pendiente":
        parts.append("<section><h2>Preferencias pendientes de revisión</h2><p>" + escape(MIGRATION[1]) +
                     " Revisa las dos opciones en Configuración de la aplicación y vuelve a iniciar.</p></section>")
    pending = transaction.status()
    if pending:
        parts.append("<section><h2>Operación pendiente</h2>" + details(pending) +
                     "<p>Los cambios seguirán bloqueados hasta resolver el expediente.</p>" +
                     form({"action": "recovery"}, "Revisar recuperación") + "</section>")
    for item in ops.catalog():
        key = item["id"]
        parts.append(f"<section><h2>{escape(item['name'])} · {escape(item['type'])}</h2>")
        for source, path in ops.known_paths(item).items():
            try:
                data = ops.inspect(item, source)
                parts.append(f"<h3>{escape(source)}</h3>" + details(data))
                if data["instalado"]:
                    parts.append(form({"action": "inventory", "key": key, "source": source}, "Inventario SHA-256"))
                    if not pending:
                        parts.append(form({"action": "remove", "key": key, "source": source}, "Revisar eliminación"))
                if source != "hacs" and not pending:
                    parts.append(form({"action": "install", "key": key, "source": source}, "Revisar instalación / actualización"))
                if item["type"] == "integration" and not pending:
                    choices = list(ops.available_backups(item))
                    if choices:
                        options = "".join(f'<option value="{escape(name)}">{escape(label)}</option>' for name, label in choices)
                        parts.append(f'<p>Restaurar respaldo (más reciente primero)</p><form method="post" action="./">'
                                     f'<input type="hidden" name="csrf" value="{CSRF}"><input type="hidden" name="action" value="restore">'
                                     f'<input type="hidden" name="key" value="{escape(key)}"><input type="hidden" name="source" value="{escape(source)}">'
                                     f'<label>Respaldo <select name="backup">{options}</select></label> <button>Revisar restauración</button></form>')
                    else:
                        parts.append("<p>No hay respaldos válidos disponibles.</p>")
            except Exception as error:
                parts.append(f"<p>{escape(path)}: {escape(error)}</p>")
        parts.append("</section>")
    if not pending:
        parts.append("<section><h2>Diagnóstico</h2>" + form({"action": "diagnostic"}, "Ejecutar diagnóstico") + "</section>")
    parts.append(f'''<section><h2>Inventario manual (casos excepcionales)</h2>
<form method="post" action="./"><input type="hidden" name="csrf" value="{CSRF}"><input type="hidden" name="action" value="manual">
<label>Tipo <select name="kind"><option value="frontend">Tarjeta</option><option value="integration">Integración</option></select></label>
<label>Nombre <input name="name" required></label><label>Versión indicada <input name="version"></label>
<label>Ruta <input name="path" required></label><button>Generar inventario</button></form></section>''')
    return page("".join(parts))


def create_pending(plan):
    now = time.monotonic()
    for token, (deadline, _) in list(PENDING.items()):
        if deadline < now:
            del PENDING[token]
    if len(PENDING) >= 32:
        PENDING.pop(next(iter(PENDING)))
    token = secrets.token_urlsafe(32)
    PENDING[token] = (now + TTL, plan)
    return token


def confirm(token):
    pending = PENDING.pop(token, None)
    if pending is None or pending[0] < time.monotonic():
        raise ValueError("Confirmación caducada o ya utilizada. Vuelve a revisar.")
    plan = pending[1]
    if "recuperación" in plan:
        return transaction.recover(plan["recuperación"], plan["elección"])
    return ops.execute(plan)


def cancel(token):
    PENDING.pop(token, None)
    return page('<h2>Operación cancelada</h2><p>La confirmación ha quedado invalidada.</p>')


def handle(fields):
    if not secrets.compare_digest(fields.get("csrf", ""), CSRF):
        raise ValueError("Formulario caducado. Abre de nuevo la interfaz.")
    action = fields.get("action")
    if action == "confirm":
        return page("<h2>Resultado</h2><pre>" + escape(confirm(fields["token"])) + "</pre>")
    if action == "cancel":
        return cancel(fields["token"])
    if action == "recovery":
        try:
            plan = transaction.recovery_review()
        except (ValueError, OSError, RuntimeError) as error:
            return page("<h2>Recuperación pendiente</h2><p>" + escape(error) +
                        "</p><p>Conserva los datos y consulta el procedimiento de resolución manual.</p>")
        labels = {"rollback": "Restaurar estado anterior", "complete": "Completar operación original"}
        return page("<h2>Revisión de recuperación</h2><pre>" + escape(json.dumps(plan, ensure_ascii=False, indent=2)) + "</pre>" +
                    "".join(form({"action": "recovery-review", "choice": choice}, labels[choice]) for choice in plan["opciones"]))
    if action == "recovery-review":
        plan = transaction.recovery_review()
        choice = fields["choice"]
        if choice not in plan["opciones"]:
            raise ValueError("La alternativa de recuperación ya no está disponible")
        token = create_pending({"recuperación": plan, "elección": choice})
        label = "Restaurar estado anterior" if choice == "rollback" else "Completar operación original"
        return page("<h2>Confirmar recuperación</h2><p>" + label + "</p><pre>" + escape(json.dumps(plan, ensure_ascii=False, indent=2)) + "</pre>" +
                    form({"action": "confirm", "token": token}, "Confirmar recuperación") +
                    form({"action": "cancel", "token": token}, "Cancelar", link=True), return_token=token)
    if action == "inventory":
        message = ops.inventory_report(fields["key"], fields["source"])
    elif action == "diagnostic":
        transaction.require_idle()
        for directory in (ops.ROOT / "www", ops.ROOT / "custom_components", ops.ROOT / "ui-manager"):
            ops.safe_path(directory)
        for name in ("diagnostics", "state", "reports"):
            ops.snapshot(ops.ROOT / "ui-manager" / name)
        options = {item["option"]: False for item in ops.catalog()}
        options.update(preferences.effective())
        code, output = ops.run_script("preflight.py", [ops.CATALOG, "--mode", "SOLO DIAGNÓSTICO"], options)
        message = f"Diagnóstico (código {code})\n{output}"
    elif action == "manual":
        path = ops.safe_path(ops.ROOT / fields["path"] if not fields["path"].startswith("/") else ops.Path(fields["path"]))
        ops.snapshot(path)
        if not (path.is_relative_to(ops.ROOT / "www") or path.is_relative_to(ops.ROOT / "custom_components")):
            raise ValueError("Usa una ruta de www o custom_components")
        if fields["kind"] == "frontend":
            result = ops.inventory.inventory_frontend(path, fields["name"], fields.get("version", ""))
        elif fields["kind"] == "integration":
            result = ops.inventory.inventory_integration(path, fields["name"], fields.get("version", ""))
        else:
            raise ValueError("Tipo desconocido")
        message = ops.report("INVENTARIO MANUAL SOLO LECTURA\n" + str(path) + "\n" + json.dumps(result, ensure_ascii=False, indent=2))
    elif action in {"remove", "restore", "install"}:
        transaction.require_idle()
        plan = ops.review(action, fields["key"], fields["source"], fields.get("backup", ""))
        token = create_pending(plan)
        return page("<h2>Revisión previa</h2><p>Comprueba las rutas, archivos y consecuencias antes de confirmar. La revisión caduca en 10 minutos.</p>"
                    + "<pre>" + escape(json.dumps(plan, ensure_ascii=False, indent=2)) + "</pre>"
                    + form({"action": "confirm", "token": token}, "Confirmar operación")
                    + form({"action": "cancel", "token": token}, "Cancelar", link=True), return_token=token)
    else:
        raise ValueError("Operación desconocida")
    return page("<h2>Resultado</h2><pre>" + escape(message) + "</pre>")


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        return self.client_address[0] == "172.30.32.2"

    def respond(self, content, status=200):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if urlsplit(self.path).path != "/":
            return self.send_error(404)
        self.respond(home())

    def do_POST(self):
        if not self.allowed():
            return self.send_error(403)
        if urlsplit(self.path).path != "/":
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                raise ValueError("Formulario inválido")
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Tipo de formulario inválido")
            self.connection.settimeout(15)
            fields = {key: values[0] for key, values in parse_qs(self.rfile.read(length).decode(), max_num_fields=20).items()}
            self.respond(handle(fields))
        except Exception as error:
            print(f"Operación rechazada o incompleta: {error}", flush=True)
            self.respond(page("<h2>Operación rechazada o incompleta</h2><pre>" + escape(error) + "</pre><p>Consulta el estado actual antes de volver a actuar.</p>"), 400)


if __name__ == "__main__":
    MIGRATION = preferences.migrate()
    print(f"[preferencias] {MIGRATION[0]}: {MIGRATION[1]}", flush=True)
    if transaction.status():
        print("[recuperación] Operación pendiente; se requiere revisión explícita.", flush=True)
    print("Smart Home UI Manager iniciado. Esperando una acción explícita en la interfaz Ingress.", flush=True)
    HTTPServer(("0.0.0.0", 8099), Handler).serve_forever()
