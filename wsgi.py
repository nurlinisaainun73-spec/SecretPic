import json
import app
import lsb


def application(environ, start_response):
    path = environ.get("PATH_INFO", "/")

    def kirim(status, ctype, data):
        start_response(status, [("Content-Type", ctype), ("Content-Length", str(len(data)))])
        return [data]

    def kirim_json(status, obj):
        return kirim(status, "application/json; charset=utf-8", json.dumps(obj).encode("utf-8"))

    if environ["REQUEST_METHOD"] == "GET":
        item = app.STATIC.get(path)
        if not item:
            return kirim("404 Not Found", "text/plain", b"Tidak ditemukan")
        return kirim("200 OK", item[1], (app.BASE / item[0]).read_bytes())

    func = app.ROUTES.get(path)
    if not func:
        return kirim_json("404 Not Found", {"error": "Tidak ditemukan."})
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
        if length <= 0 or length > app.MAX_BODY:
            return kirim_json("400 Bad Request", {"error": "Ukuran data tidak valid atau terlalu besar."})
        body = json.loads(environ["wsgi.input"].read(length).decode("utf-8"))
        return kirim_json("200 OK", func(body))
    except lsb.PasswordRequired as e:
        return kirim_json("400 Bad Request", {"error": str(e), "need_password": True})
    except lsb.SecretPicError as e:
        return kirim_json("400 Bad Request", {"error": str(e)})
    except Exception:
        return kirim_json("500 Internal Server Error", {"error": "Terjadi kesalahan di server."})
