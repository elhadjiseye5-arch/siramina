#!/usr/bin/env python3
"""
SIRAMINA — Serveur du site (vitrine, commandes, espace admin).
Aucune installation requise : Python 3.8+ uniquement (bibliothèque standard).

Lancer :  python3 server.py
Puis ouvrir http://localhost:8000  (admin : http://localhost:8000/admin)
"""
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(BASE, "public")
UPLOADS = os.path.join(BASE, "uploads")
DATA = os.path.join(BASE, "data")
DB_PATH = os.path.join(DATA, "siramina.db")
PORT = int(os.environ.get("PORT", "8000"))
MAX_UPLOAD = 250 * 1024 * 1024  # 250 Mo par envoi (vidéos)
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v", ".3gp"}

os.makedirs(UPLOADS, exist_ok=True)
os.makedirs(DATA, exist_ok=True)

DB_LOCK = threading.Lock()
SESSIONS = {}  # token -> expiration
SESSION_TTL = 7 * 24 * 3600
LOGIN_ATTEMPTS = {}  # ip -> [timestamps]

ORDER_STATUSES = ["Nouvelle", "Confirmée", "En confection", "Prête", "Expédiée", "Livrée", "Annulée"]

DEFAULT_SETTINGS = {
    "shop_name": "SIRAMINA",
    "whatsapp": ["+221770294343", "+221776615353"],
    "phones_display": ["+221 77 029 43 43", "+221 77 661 53 53"],
    "instagram": "https://www.instagram.com/siramina",
    "facebook": "https://www.facebook.com/siramina",
    "tiktok": "https://www.tiktok.com/@siramina",
    "address": "Dakar, Sénégal",
    "categories": ["Costumes africains", "Prêt-à-porter", "Habillement de classe", "Accessoires"],
    "rates": {"EUR": 655.957, "USD": 600},
    "zones": [
        {"id": "dakar", "label": "Dakar et banlieue", "fee": 2000, "delay": "24 à 48h", "cod": True},
        {"id": "senegal", "label": "Régions du Sénégal", "fee": 4000, "delay": "2 à 4 jours", "cod": True},
        {"id": "boutique", "label": "Retrait à l'atelier (gratuit)", "fee": 0, "delay": "Dès que prêt", "cod": True},
        {"id": "afrique", "label": "Afrique (hors Sénégal)", "fee": 20000, "delay": "5 à 10 jours", "cod": False},
        {"id": "europe", "label": "Europe", "fee": 30000, "delay": "5 à 10 jours", "cod": False},
        {"id": "amerique", "label": "Amérique du Nord", "fee": 40000, "delay": "7 à 14 jours", "cod": False},
        {"id": "monde", "label": "Autre pays", "fee": 45000, "delay": "7 à 15 jours", "cod": False},
    ],
    "payments": [
        {"id": "wave", "label": "Wave", "info": "Envoyez le montant au +221 77 029 43 43 (SIRAMINA) avec votre numéro de commande.", "intl": True},
        {"id": "om", "label": "Orange Money", "info": "Envoyez le montant au +221 77 661 53 53 (SIRAMINA) avec votre numéro de commande.", "intl": False},
        {"id": "cod", "label": "Paiement à la livraison", "info": "Vous payez en espèces ou par Wave/Orange Money à la réception.", "intl": False, "cod_only": True},
        {"id": "transfert", "label": "Western Union / Ria / MoneyGram", "info": "Nous vous envoyons les coordonnées du bénéficiaire par WhatsApp après confirmation.", "intl": True},
        {"id": "virement", "label": "Virement bancaire / Carte", "info": "Nous vous envoyons un lien de paiement sécurisé ou un RIB par WhatsApp.", "intl": True},
    ],
    "announcement": "Livraison partout au Sénégal et dans le monde · Confection sur mesure",
    "hero_title": "L'élégance africaine, taillée pour vous",
    "hero_text": "Costumes africains, prêt-à-porter et habillement de classe. Commandez en quelques clics, nous livrons au Sénégal et partout dans la diaspora.",
}


# --------------------------------------------------------------------------- base de données
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with DB_LOCK, db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT,
                gender TEXT DEFAULT 'Mixte',
                price INTEGER NOT NULL DEFAULT 0,
                old_price INTEGER,
                description TEXT DEFAULT '',
                sizes TEXT DEFAULT 'S,M,L,XL,XXL',
                colors TEXT DEFAULT '',
                custom INTEGER DEFAULT 1,
                featured INTEGER DEFAULT 0,
                active INTEGER DEFAULT 1,
                delay TEXT DEFAULT '',
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                kind TEXT NOT NULL,
                filename TEXT NOT NULL,
                sort INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                number TEXT UNIQUE,
                name TEXT, phone TEXT, email TEXT,
                country TEXT, city TEXT, address TEXT,
                zone TEXT, zone_label TEXT, delivery_fee INTEGER,
                payment TEXT, payment_label TEXT,
                notes TEXT, items TEXT,
                subtotal INTEGER, total INTEGER,
                currency TEXT,
                status TEXT DEFAULT 'Nouvelle',
                admin_note TEXT DEFAULT '',
                created_at TEXT, updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        existing = {r["key"] for r in c.execute("SELECT key FROM settings")}
        for k, v in DEFAULT_SETTINGS.items():
            if k not in existing:
                c.execute("INSERT INTO settings(key, value) VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))
        if "admin_password" not in existing:
            pwd = os.environ.get("SIRAMINA_ADMIN_PASSWORD") or ("siramina-" + secrets.token_hex(3))
            c.execute("INSERT INTO settings(key, value) VALUES (?, ?)", ("admin_password", json.dumps(hash_password(pwd))))
            with open(os.path.join(DATA, "MOT_DE_PASSE_ADMIN.txt"), "w") as f:
                f.write("Mot de passe de l'espace admin SIRAMINA : %s\n"
                        "Changez-le dans Admin > Réglages, puis supprimez ce fichier.\n" % pwd)
            print("\n  >>> Mot de passe admin initial : %s  (aussi dans data/MOT_DE_PASSE_ADMIN.txt)\n" % pwd)
        if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            seed_products(c)


def seed_products(c):
    now = datetime.now().isoformat(timespec="seconds")
    demo = [
        ("Grand Boubou Brodé Royal", "Costumes africains", "Homme", 85000, None,
         "Grand boubou trois pièces en bazin riche, broderie main ton sur ton. Idéal pour les cérémonies, Tabaski et mariages.",
         "M,L,XL,XXL,3XL", "Blanc,Bleu nuit,Bordeaux", 1, 1, "7 à 10 jours"),
        ("Kaftan Sénateur Brodé", "Costumes africains", "Homme", 55000, 65000,
         "Ensemble kaftan et pantalon, coupe ajustée, broderie au col et aux poignets.",
         "S,M,L,XL,XXL", "Noir,Beige,Vert émeraude", 1, 1, "5 à 7 jours"),
        ("Robe Wax Signature", "Prêt-à-porter", "Femme", 35000, None,
         "Robe longue en wax premium, taille cintrée, manches bouffantes. Disponible en plusieurs motifs.",
         "XS,S,M,L,XL", "Motif bronze,Motif indigo", 1, 1, "Prêt à expédier"),
        ("Costume 3 pièces Prestige", "Habillement de classe", "Homme", 120000, None,
         "Costume veste, gilet et pantalon en laine légère. Coupe slim, finitions main. Retouches offertes.",
         "46,48,50,52,54,56", "Noir,Bleu marine,Gris anthracite", 1, 1, "10 à 14 jours"),
        ("Ensemble Taille Basse Brodé", "Costumes africains", "Femme", 70000, None,
         "Taille basse en bazin avec broderie dorée, foulard assorti offert.",
         "S,M,L,XL,XXL", "Or,Fuchsia,Blanc cassé", 1, 0, "7 à 10 jours"),
        ("Chemise Wax Homme", "Prêt-à-porter", "Homme", 18000, None,
         "Chemise manches courtes en wax, col classique. Parfaite pour le quotidien.",
         "S,M,L,XL,XXL", "Motif bronze,Motif vert", 0, 0, "Prêt à expédier"),
    ]
    for d in demo:
        c.execute(
            "INSERT INTO products(name, category, gender, price, old_price, description, sizes, colors, custom, featured, delay, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", d + (now,))


def get_settings(include_private=False):
    with db() as c:
        rows = c.execute("SELECT key, value FROM settings").fetchall()
    s = {r["key"]: json.loads(r["value"]) for r in rows}
    if not include_private:
        s.pop("admin_password", None)
    return s


def set_setting(key, value):
    with DB_LOCK, db() as c:
        c.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))


def hash_password(pwd, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pwd.encode(), salt.encode(), 200000).hex()
    return {"salt": salt, "hash": h}


def check_password(pwd):
    stored = get_settings(True).get("admin_password")
    if not stored:
        return False
    return hmac.compare_digest(hash_password(pwd, stored["salt"])["hash"], stored["hash"])


def product_dict(row, c):
    p = dict(row)
    p["media"] = [dict(m) for m in c.execute(
        "SELECT id, kind, filename FROM media WHERE product_id=? ORDER BY sort, id", (p["id"],))]
    for m in p["media"]:
        m["url"] = "/uploads/" + m["filename"]
    p["sizes"] = [s.strip() for s in (p["sizes"] or "").split(",") if s.strip()]
    p["colors"] = [s.strip() for s in (p["colors"] or "").split(",") if s.strip()]
    p["custom"] = bool(p["custom"])
    p["featured"] = bool(p["featured"])
    p["active"] = bool(p["active"])
    return p


# --------------------------------------------------------------------------- multipart
def parse_multipart(body, content_type):
    m = re.search(r'boundary="?([^";]+)"?', content_type)
    if not m:
        raise ValueError("boundary manquant")
    boundary = ("--" + m.group(1)).encode()
    fields, files = {}, []
    for part in body.split(boundary)[1:]:
        if part.startswith(b"--"):
            break
        part = part[2:] if part.startswith(b"\r\n") else part
        head, _, data = part.partition(b"\r\n\r\n")
        if data.endswith(b"\r\n"):
            data = data[:-2]
        headers = head.decode("utf-8", "replace")
        name = re.search(r'name="([^"]*)"', headers)
        fname = re.search(r'filename="([^"]*)"', headers)
        if not name:
            continue
        if fname is not None:
            if fname.group(1) and data:
                files.append({"field": name.group(1), "filename": fname.group(1), "data": data})
        else:
            fields.setdefault(name.group(1), []).append(data.decode("utf-8", "replace"))
    return {k: v[0] if len(v) == 1 else v for k, v in fields.items()}, files


def save_upload(f):
    ext = os.path.splitext(f["filename"].lower())[1]
    if ext in IMAGE_EXT:
        kind = "image"
    elif ext in VIDEO_EXT:
        kind = "video"
    else:
        return None
    name = "%s-%s%s" % (int(time.time()), secrets.token_hex(6), ext)
    with open(os.path.join(UPLOADS, name), "wb") as out:
        out.write(f["data"])
    return kind, name


def to_int(v, default=0):
    try:
        return int(float(str(v).replace(" ", "").replace(",", ".")))
    except (TypeError, ValueError):
        return default


def clean(v, maxlen=500):
    return str(v or "").strip()[:maxlen]


# --------------------------------------------------------------------------- serveur HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "Siramina/1.0"

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            print("[%s] %s" % (self.log_date_time_string(), fmt % args))

    # ---- utilitaires
    def send_json(self, data, status=200, headers=None):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def error(self, msg, status=400):
        self.send_json({"error": msg}, status)

    def read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_UPLOAD:
            raise ValueError("Fichier trop lourd (250 Mo maximum par envoi)")
        return self.rfile.read(n) if n else b""

    def read_json(self):
        try:
            return json.loads(self.read_body() or b"{}")
        except json.JSONDecodeError:
            raise ValueError("Données invalides")

    def is_admin(self):
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        tok = jar.get("siramina_admin")
        if not tok:
            return False
        exp = SESSIONS.get(tok.value)
        if not exp or exp < time.time():
            SESSIONS.pop(tok.value, None)
            return False
        return True

    def same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        return urlparse(origin).netloc == self.headers.get("Host")

    def serve_file(self, path, cache=True):
        if not os.path.isfile(path):
            return self.error("Introuvable", 404)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b or 0))
            end = int(b) if (a and b) else size - 1
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        else:
            self.send_response(200)
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "public, max-age=86400" if cache else "no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(1024 * 256, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                remaining -= len(chunk)

    # ---- routage
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        url = urlparse(self.path)
        path = unquote(url.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if path.startswith("/api/"):
                if method != "GET" and not self.same_origin():
                    return self.error("Origine refusée", 403)
                return self.api(method, path[4:], q)
            if method != "GET":
                return self.error("Méthode non autorisée", 405)
            if path.startswith("/uploads/"):
                name = os.path.basename(path)
                return self.serve_file(os.path.join(UPLOADS, name))
            if path in ("/admin", "/admin/"):
                return self.serve_file(os.path.join(PUBLIC, "admin.html"), cache=False)
            if path == "/" or not os.path.splitext(path)[1]:
                return self.serve_file(os.path.join(PUBLIC, "index.html"), cache=False)
            full = os.path.realpath(os.path.join(PUBLIC, path.lstrip("/")))
            if not full.startswith(os.path.realpath(PUBLIC) + os.sep):
                return self.error("Interdit", 403)
            return self.serve_file(full, cache=not full.endswith((".js", ".css", ".html")))
        except ValueError as e:
            return self.error(str(e))
        except Exception as e:  # pragma: no cover
            import traceback
            traceback.print_exc()
            return self.error("Erreur serveur : %s" % e, 500)

    def api(self, method, path, q):
        # ---------------- public
        if method == "GET" and path == "/settings":
            return self.send_json(get_settings())

        if method == "GET" and path == "/products":
            sql = "SELECT * FROM products WHERE active=1"
            args = []
            if q.get("category"):
                sql += " AND category=?"
                args.append(q["category"])
            if q.get("featured"):
                sql += " AND featured=1"
            sql += " ORDER BY featured DESC, id DESC"
            with db() as c:
                return self.send_json([product_dict(r, c) for r in c.execute(sql, args)])

        m = re.fullmatch(r"/products/(\d+)", path)
        if method == "GET" and m:
            with db() as c:
                r = c.execute("SELECT * FROM products WHERE id=? AND active=1", (m.group(1),)).fetchone()
                if not r:
                    return self.error("Article introuvable", 404)
                return self.send_json(product_dict(r, c))

        if method == "POST" and path == "/orders":
            return self.create_order(self.read_json())

        if method == "GET" and path == "/orders/track":
            num = clean(q.get("number"), 30).upper()
            phone = re.sub(r"\D", "", q.get("phone", ""))[-8:]
            with db() as c:
                r = c.execute("SELECT * FROM orders WHERE number=?", (num,)).fetchone()
            if not r or len(phone) < 8 or not re.sub(r"\D", "", r["phone"]).endswith(phone):
                return self.error("Aucune commande trouvée avec ce numéro et ce téléphone.", 404)
            o = dict(r)
            o["items"] = json.loads(o["items"])
            for k in ("email", "address", "admin_note"):
                o.pop(k, None)
            o["statuses"] = ORDER_STATUSES
            return self.send_json(o)

        # ---------------- admin
        if method == "POST" and path == "/admin/login":
            ip = self.client_address[0]
            now = time.time()
            tries = [t for t in LOGIN_ATTEMPTS.get(ip, []) if now - t < 900]
            if len(tries) >= 8:
                return self.error("Trop d'essais. Réessayez dans 15 minutes.", 429)
            data = self.read_json()
            if not check_password(str(data.get("password", ""))):
                tries.append(now)
                LOGIN_ATTEMPTS[ip] = tries
                return self.error("Mot de passe incorrect", 401)
            LOGIN_ATTEMPTS.pop(ip, None)
            tok = secrets.token_urlsafe(32)
            SESSIONS[tok] = now + SESSION_TTL
            return self.send_json({"ok": True}, headers={
                "Set-Cookie": "siramina_admin=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (tok, SESSION_TTL)})

        if path == "/admin/logout":
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            if jar.get("siramina_admin"):
                SESSIONS.pop(jar["siramina_admin"].value, None)
            return self.send_json({"ok": True}, headers={"Set-Cookie": "siramina_admin=; Path=/; Max-Age=0"})

        if path.startswith("/admin/"):
            if not self.is_admin():
                return self.error("Veuillez vous connecter", 401)
            return self.admin_api(method, path[6:], q)

        return self.error("Route inconnue", 404)

    # ---------------------------------------------------------------- commandes
    def create_order(self, d):
        s = get_settings()
        name, phone = clean(d.get("name"), 120), clean(d.get("phone"), 40)
        if len(name) < 2:
            raise ValueError("Merci d'indiquer votre nom.")
        if len(re.sub(r"\D", "", phone)) < 8:
            raise ValueError("Merci d'indiquer un numéro de téléphone valide.")
        zone = next((z for z in s["zones"] if z["id"] == d.get("zone")), None)
        if not zone:
            raise ValueError("Merci de choisir un mode de livraison.")
        pay = next((p for p in s["payments"] if p["id"] == d.get("payment")), None)
        if not pay:
            raise ValueError("Merci de choisir un moyen de paiement.")
        if pay.get("cod_only") and not zone.get("cod"):
            raise ValueError("Le paiement à la livraison n'est disponible qu'au Sénégal.")
        raw_items = d.get("items") or []
        if not raw_items or len(raw_items) > 50:
            raise ValueError("Votre panier est vide.")
        items, subtotal = [], 0
        with db() as c:
            for it in raw_items:
                r = c.execute("SELECT * FROM products WHERE id=? AND active=1", (to_int(it.get("id")),)).fetchone()
                if not r:
                    raise ValueError("Un article de votre panier n'est plus disponible.")
                qty = max(1, min(20, to_int(it.get("qty"), 1)))
                meas = it.get("measurements") or {}
                items.append({
                    "id": r["id"], "name": r["name"], "price": r["price"], "qty": qty,
                    "size": clean(it.get("size"), 30), "color": clean(it.get("color"), 40),
                    "fit": clean(it.get("fit"), 40),
                    "measurements": {clean(k, 40): clean(v, 20) for k, v in list(meas.items())[:15]} if isinstance(meas, dict) else {},
                })
                subtotal += r["price"] * qty
            now = datetime.now()
            total = subtotal + int(zone["fee"])
            with DB_LOCK:
                cur = c.execute(
                    "INSERT INTO orders(name, phone, email, country, city, address, zone, zone_label, delivery_fee, payment,"
                    " payment_label, notes, items, subtotal, total, currency, status, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (name, phone, clean(d.get("email"), 120), clean(d.get("country"), 60), clean(d.get("city"), 80),
                     clean(d.get("address"), 300), zone["id"], zone["label"], int(zone["fee"]), pay["id"], pay["label"],
                     clean(d.get("notes"), 1000), json.dumps(items, ensure_ascii=False), subtotal, total,
                     clean(d.get("currency"), 5) or "XOF", "Nouvelle", now.isoformat(timespec="seconds"),
                     now.isoformat(timespec="seconds")))
                number = "SIR-%s%03d" % (now.strftime("%y%m"), cur.lastrowid)
                c.execute("UPDATE orders SET number=? WHERE id=?", (number, cur.lastrowid))
        return self.send_json({"ok": True, "number": number, "total": total, "subtotal": subtotal,
                               "delivery_fee": zone["fee"], "payment": pay, "zone": zone, "items": items}, 201)

    # ---------------------------------------------------------------- admin
    def admin_api(self, method, path, q):
        if method == "GET" and path == "/me":
            return self.send_json({"ok": True})

        if method == "GET" and path == "/stats":
            with db() as c:
                st = {
                    "products": c.execute("SELECT COUNT(*) FROM products").fetchone()[0],
                    "new_orders": c.execute("SELECT COUNT(*) FROM orders WHERE status='Nouvelle'").fetchone()[0],
                    "orders": c.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
                    "revenue": c.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status NOT IN ('Annulée','Nouvelle')").fetchone()[0],
                    "in_progress": c.execute("SELECT COUNT(*) FROM orders WHERE status IN ('Confirmée','En confection','Prête','Expédiée')").fetchone()[0],
                }
            return self.send_json(st)

        if method == "GET" and path == "/products":
            with db() as c:
                return self.send_json([product_dict(r, c) for r in c.execute("SELECT * FROM products ORDER BY id DESC")])

        m = re.fullmatch(r"/products(?:/(\d+))?", path)
        if method == "POST" and m:
            return self.save_product(m.group(1))
        if method == "DELETE" and m and m.group(1):
            with DB_LOCK, db() as c:
                files = [r["filename"] for r in c.execute("SELECT filename FROM media WHERE product_id=?", (m.group(1),))]
                c.execute("DELETE FROM products WHERE id=?", (m.group(1),))
            for f in files:
                try:
                    os.remove(os.path.join(UPLOADS, f))
                except OSError:
                    pass
            return self.send_json({"ok": True})

        m = re.fullmatch(r"/media/(\d+)", path)
        if method == "DELETE" and m:
            with DB_LOCK, db() as c:
                r = c.execute("SELECT filename FROM media WHERE id=?", (m.group(1),)).fetchone()
                c.execute("DELETE FROM media WHERE id=?", (m.group(1),))
            if r:
                try:
                    os.remove(os.path.join(UPLOADS, r["filename"]))
                except OSError:
                    pass
            return self.send_json({"ok": True})
        m = re.fullmatch(r"/media/(\d+)/first", path)
        if method == "POST" and m:
            with DB_LOCK, db() as c:
                r = c.execute("SELECT product_id FROM media WHERE id=?", (m.group(1),)).fetchone()
                if r:
                    c.execute("UPDATE media SET sort=sort+1 WHERE product_id=?", (r["product_id"],))
                    c.execute("UPDATE media SET sort=0 WHERE id=?", (m.group(1),))
            return self.send_json({"ok": True})

        if method == "GET" and path == "/orders":
            sql, args = "SELECT * FROM orders", []
            if q.get("status"):
                sql += " WHERE status=?"
                args.append(q["status"])
            sql += " ORDER BY id DESC LIMIT 500"
            with db() as c:
                rows = [dict(r) for r in c.execute(sql, args)]
            for r in rows:
                r["items"] = json.loads(r["items"])
            return self.send_json({"orders": rows, "statuses": ORDER_STATUSES})

        m = re.fullmatch(r"/orders/(\d+)", path)
        if method == "POST" and m:
            d = self.read_json()
            sets, args = [], []
            if d.get("status") in ORDER_STATUSES:
                sets.append("status=?")
                args.append(d["status"])
            if "admin_note" in d:
                sets.append("admin_note=?")
                args.append(clean(d["admin_note"], 2000))
            if sets:
                sets.append("updated_at=?")
                args += [datetime.now().isoformat(timespec="seconds"), m.group(1)]
                with DB_LOCK, db() as c:
                    c.execute("UPDATE orders SET %s WHERE id=?" % ", ".join(sets), args)
            return self.send_json({"ok": True})
        if method == "DELETE" and m:
            with DB_LOCK, db() as c:
                c.execute("DELETE FROM orders WHERE id=?", (m.group(1),))
            return self.send_json({"ok": True})

        if method == "GET" and path == "/settings":
            return self.send_json(get_settings())
        if method == "POST" and path == "/settings":
            d = self.read_json()
            for k in DEFAULT_SETTINGS:
                if k in d:
                    set_setting(k, d[k])
            return self.send_json({"ok": True})
        if method == "POST" and path == "/password":
            d = self.read_json()
            if not check_password(str(d.get("current", ""))):
                return self.error("Mot de passe actuel incorrect", 401)
            new = str(d.get("new", ""))
            if len(new) < 8:
                return self.error("Le nouveau mot de passe doit faire au moins 8 caractères")
            set_setting("admin_password", hash_password(new))
            return self.send_json({"ok": True})

        return self.error("Route inconnue", 404)

    def save_product(self, pid):
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            raise ValueError("Format invalide")
        fields, files = parse_multipart(self.read_body(), ctype)
        name = clean(fields.get("name"), 150)
        if not name:
            raise ValueError("Le nom de l'article est obligatoire")
        vals = (
            name, clean(fields.get("category"), 80), clean(fields.get("gender"), 20) or "Mixte",
            to_int(fields.get("price")), to_int(fields.get("old_price"), 0) or None,
            clean(fields.get("description"), 4000), clean(fields.get("sizes"), 300), clean(fields.get("colors"), 300),
            1 if fields.get("custom") in ("1", "on", "true") else 0,
            1 if fields.get("featured") in ("1", "on", "true") else 0,
            1 if fields.get("active", "1") in ("1", "on", "true") else 0,
            clean(fields.get("delay"), 60),
        )
        with DB_LOCK, db() as c:
            if pid:
                if not c.execute("SELECT 1 FROM products WHERE id=?", (pid,)).fetchone():
                    return self.error("Article introuvable", 404)
                c.execute("UPDATE products SET name=?, category=?, gender=?, price=?, old_price=?, description=?, sizes=?,"
                          " colors=?, custom=?, featured=?, active=?, delay=? WHERE id=?", vals + (pid,))
            else:
                cur = c.execute("INSERT INTO products(name, category, gender, price, old_price, description, sizes, colors,"
                                " custom, featured, active, delay, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                vals + (datetime.now().isoformat(timespec="seconds"),))
                pid = cur.lastrowid
            start = c.execute("SELECT COALESCE(MAX(sort), -1) + 1 FROM media WHERE product_id=?", (pid,)).fetchone()[0]
            rejected = []
            for i, f in enumerate(files):
                saved = save_upload(f)
                if not saved:
                    rejected.append(f["filename"])
                    continue
                c.execute("INSERT INTO media(product_id, kind, filename, sort) VALUES (?,?,?,?)", (pid, saved[0], saved[1], start + i))
            r = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
            return self.send_json({"ok": True, "product": product_dict(r, c), "rejected": rejected})


if __name__ == "__main__":
    mimetypes.add_type("video/mp4", ".m4v")
    mimetypes.add_type("video/quicktime", ".mov")
    mimetypes.add_type("image/webp", ".webp")
    init_db()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("SIRAMINA en ligne sur http://localhost:%d  —  admin : http://localhost:%d/admin" % (PORT, PORT))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
