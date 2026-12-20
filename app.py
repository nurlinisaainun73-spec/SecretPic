"""SecretPic - server lokal tanpa library luar (hanya modul bawaan Python).

Jalankan:  python app.py   (browser terbuka otomatis di http://localhost:8501)
"""
import base64
import binascii
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lsb

BASE = Path(__file__).parent
HOST, PORT = "127.0.0.1", 8501          # hanya bisa diakses dari komputer sendiri
MAX_BODY = 20 * 1024 * 1024             # batas ukuran request (byte)
MIN_PASSWORD = 4

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
    "/logo.png": ("logo.png", "image/png"),
}


def read_image(body: dict):
    """Ambil gambar (base64) dari request, validasi, lalu decode ke RGB."""
    try:
        raw = base64.b64decode(body.get("image", ""), validate=True)
    except (binascii.Error, ValueError):
        raise lsb.SecretPicError("Data gambar tidak valid.")
    return lsb.load_png(raw)


def api_info(body):
    w, h, _ = read_image(body)
    return {
        "width": w,
        "height": h,
        "capacity": lsb.capacity_bytes(w, h),
        "capacity_password": lsb.capacity_bytes(w, h, with_password=True),
    }


def api_hide(body):
    password = body.get("password", "")
    if password and len(password) < MIN_PASSWORD:
        raise lsb.SecretPicError(f"Password minimal {MIN_PASSWORD} karakter.")
    w, h, rgb = read_image(body)
    png = lsb.hide(w, h, rgb, body.get("message", ""), password)
    return {"image": base64.b64encode(png).decode("ascii")}


def api_extract(body):
    w, h, rgb = read_image(body)
    return {"message": lsb.extract(w, h, rgb, body.get("password", ""))}


ROUTES = {"/api/info": api_info, "/api/hide": api_hide, "/api/extract": api_extract}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, ctype, payload: bytes):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status, obj):
        self._send(status, "application/json; charset=utf-8", json.dumps(obj).encode("utf-8"))

    def do_GET(self):
        item = STATIC.get(self.path.split("?")[0])
        if not item:
            return self._send(404, "text/plain; charset=utf-8", b"Tidak ditemukan")
        self._send(200, item[1], (BASE / item[0]).read_bytes())

    def do_POST(self):
        func = ROUTES.get(self.path)
        if not func:
            return self._json(404, {"error": "Tidak ditemukan."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                return self._json(400, {"error": "Ukuran data tidak valid atau terlalu besar."})
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            self._json(200, func(body))
        except lsb.PasswordRequired as e:
            self._json(400, {"error": str(e), "need_password": True})
        except lsb.SecretPicError as e:
            self._json(400, {"error": str(e)})
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"error": "Permintaan tidak valid."})
        except Exception:
            self._json(500, {"error": "Terjadi kesalahan di server."})

    def log_message(self, *args):               # matikan log tiap request
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"SecretPic berjalan di {url}  (tekan Ctrl+C untuk berhenti)")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBerhenti.")
