"""HTTP API + web app, standard library only.   python server.py  ->  http://localhost:8000

GET  /api/state                 everything the screens show (orders, chats, decisions, stock, khata, trace, summary)
POST /api/message               {"phone", "text"} or {"phone", "kind": "voice|photo", "media": {"mime", "data": base64}}
POST /api/shop-reply            {"phone", "text"}  shopkeeper's own message to a real WhatsApp customer
POST /api/transcribe           {"id": message id}   words in a voice message
POST /api/batch                 {"text": "phone: message" per line}   unseen test sequences from a file
POST /api/decide                {"id", "approve": true|false, "note"}  owner's one-tap decision
POST /api/status                {"order_id", "status": "new|packed|delivered"}
POST /api/correct               {"order_id", "line", "sku"}            owner correction, learned for next time
POST /api/item                  {"sku", "stock", "price"}              daily price / stock
POST /api/import                {"kind": "catalog|customers", "text"}  new catalog CSV or customers JSON
POST /api/reset                 reseed from data/
GET  /api/export/stock.csv | ledger.csv | trace.json,  GET /invoice/<id>?lang=en|ur,  GET /api/media/<file>
GET  /invoice/<id>.pdf?lang=en|ur   the same bill as a downloaded PDF (needs Chrome, Edge or Chromium)
"""
import base64, hmac, json, mimetypes, os, sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
import engine, llm, whatsapp

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "web", "dist")
MAX_BODY = 25_000_000
mimetypes.add_type("text/javascript", ".js")


def password():
    llm.load_env()
    return os.environ.get("APP_PASSWORD", "").strip()


class Handler(BaseHTTPRequestHandler):
    def authorized(self):
        pw = password()
        if not pw or self.path.startswith("/api/health"):
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                if hmac.compare_digest(base64.b64decode(h[6:]).decode().split(":", 1)[1].encode(), pw.encode()):
                    return True
            except Exception:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Kiryana"')
        self.end_headers()
        return False

    def send(self, status, body, ctype="application/json; charset=utf-8", name=None):
        if not isinstance(body, bytes):
            body = (json.dumps(body, ensure_ascii=False) if "json" in ctype else body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.authorized():
            return
        u = urlparse(self.path)
        p, q = u.path, parse_qs(u.query)
        try:
            if p == "/api/health":
                return self.send(200, {"ok": True})
            if p == "/api/state":
                with engine.LOCK:
                    return self.send(200, {**engine.public_state(), "whatsapp": whatsapp.public()})
            if p == "/api/sample":
                return self.send(200, {"text": open(os.path.join(ROOT, "samples", "test-messages.txt"), encoding="utf-8").read()})
            if p == "/api/export/stock.csv":
                return self.send(200, engine.stock_csv(), "text/csv; charset=utf-8", f"stock-{engine.today()}.csv")
            if p == "/api/export/ledger.csv":
                return self.send(200, engine.ledger_csv(), "text/csv; charset=utf-8", f"sales-credit-ledger-{engine.today()}.csv")
            if p == "/api/export/trace.json":
                return self.send(200, json.dumps(engine.state()["trace"], ensure_ascii=False, indent=1),
                                 "application/json; charset=utf-8", f"trace-{engine.today()}.json")
            if p.startswith("/invoice/") and p.endswith(".pdf"):
                oid, lang = int(p.rsplit("/", 1)[-1][:-4]), q.get("lang", ["en"])[0]
                lang = "ur" if lang == "ur" else "en"
                pdf = engine.invoice_pdf(oid, lang)
                if pdf:
                    return self.send(200, pdf, "application/pdf", f"invoice-{oid}-{lang}.pdf")
                self.send_response(302)  # no browser here to make the file: open the page with its print dialog
                self.send_header("Location", f"/invoice/{oid}?lang={lang}#print")
                return self.end_headers()
            if p.startswith("/invoice/"):
                return self.send(200, engine.invoice_html(int(p.rsplit("/", 1)[-1]), q.get("lang", ["en"])[0]), "text/html; charset=utf-8")
            if p.startswith("/api/media/"):
                f = os.path.join(engine.MEDIA, os.path.basename(p))
                if os.path.isfile(f):
                    return self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "application/octet-stream")
                return self.send(404, {"error": "No such file."})
            if p.startswith("/api/"):
                return self.send(404, {"error": "Unknown endpoint."})
        except (ValueError, KeyError) as e:
            return self.send(400, {"error": str(e)})
        self.static(p)

    def do_POST(self):
        if not self.authorized():
            return
        p = urlparse(self.path).path
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self.send(413, {"error": "File too large (max 25 MB)."})
            d = json.loads(self.rfile.read(n).decode("utf-8-sig") or "{}") if n else {}
            if p == "/api/message":
                media = d.get("media")
                kind = d.get("kind") or "text"
                if kind != "text" and not media:
                    raise ValueError("A voice note or photo needs media.")
                if kind == "text" and not str(d.get("text", "")).strip():
                    raise ValueError("Empty message.")
                if whatsapp.is_contact(d.get("phone", "")):
                    raise ValueError("This is a real WhatsApp customer. Reply as the shop instead.")
                tr = engine.handle(d.get("phone", ""), str(d.get("text", "")), (media["mime"], media["data"]) if media else None, kind)
                return self.send(200, {"trace": tr})
            if p == "/api/shop-reply":
                text = str(d.get("text", "")).strip()
                if not text or not whatsapp.is_contact(d.get("phone", "")):
                    raise ValueError("Type a message for a WhatsApp customer.")
                with engine.LOCK:
                    engine.say(engine.norm_phone(d["phone"]), text, by="shop")
                    engine.save()
                return self.send(200, {"ok": True})
            if p == "/api/transcribe":
                return self.send(200, engine.transcribe(int(d["id"])))
            if p == "/api/batch":
                if any(whatsapp.is_contact(line.replace("|", ":").split(":")[0].strip()) for line in str(d.get("text", "")).splitlines()):
                    raise ValueError("The file has a real WhatsApp customer's number. Practice with other numbers.")
                return self.send(200, engine.batch(str(d.get("text", ""))))
            if p == "/api/decide":
                return self.send(200, engine.decide(int(d["id"]), bool(d.get("approve")), str(d.get("note", ""))))
            if p == "/api/status":
                return self.send(200, engine.set_status(int(d["order_id"]), d.get("status")))
            if p == "/api/correct":
                return self.send(200, engine.correct(int(d["order_id"]), int(d["line"]), d.get("sku")))
            if p == "/api/item":
                return self.send(200, engine.update_item(d["sku"], d.get("stock"), d.get("price")))
            if p == "/api/import":
                engine.import_data(d.get("kind"), str(d.get("text", "")))
                return self.send(200, {"ok": True})
            if p == "/api/reset":
                engine.reset()
                return self.send(200, {"ok": True})
            return self.send(404, {"error": "Unknown endpoint."})
        except (ValueError, KeyError, TypeError) as e:
            return self.send(400, {"error": str(e)})
        except Exception as e:
            return self.send(500, {"error": f"{type(e).__name__}: {e}"})

    def static(self, path):
        if not os.path.isdir(DIST):
            return self.send(404, {"error": "Web app not built. Run `npm run build` in web/, or `npm run dev`."})
        f = os.path.normpath(os.path.join(DIST, path.lstrip("/")))
        if not f.startswith(DIST) or not os.path.isfile(f):
            f = os.path.join(DIST, "index.html")
        self.send(200, open(f, "rb").read(), mimetypes.guess_type(f)[0] or "application/octet-stream")

    def log_message(self, fmt, *args):
        sys.stderr.write(f"{self.address_string()} {fmt % args}\n")


def main():
    os.chdir(ROOT)
    llm.load_env()
    port = int(os.environ.get("PORT") or (sys.argv[1] if len(sys.argv) > 1 else 8000))
    host = os.environ.get("HOST", "127.0.0.1")
    engine.state()
    whatsapp.start(host)
    print(f"Kiryana agent on http://localhost:{port}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
