"""
SIRAMINA — API du site (vitrine, commandes, espace admin).

Deux modes, choisis automatiquement :
- En ligne sur Vercel : base de données Neon (Postgres, via son API HTTP) et fichiers dans Vercel Blob.
  Variables : DATABASE_URL (ou POSTGRES_URL), BLOB_READ_WRITE_TOKEN, SIRAMINA_ADMIN_PASSWORD.
- En local (python3 server.py) : base SQLite dans data/ et fichiers dans uploads/.

Bibliothèque standard Python uniquement.
"""
import base64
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
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")
UPLOADS = os.path.join(ROOT, "uploads")
DATA = os.path.join(ROOT, "data")

def _find_env(exact, suffixes, prefix_ok=lambda v: True):
    """Trouve une variable même si Vercel lui a ajouté un préfixe (ex. STORAGE_DATABASE_URL)."""
    for k in exact:
        if os.environ.get(k):
            return os.environ[k]
    for suf in suffixes:
        for k, v in sorted(os.environ.items()):
            if k.endswith(suf) and v and prefix_ok(v):
                return v
    return ""


DATABASE_URL = _find_env(["DATABASE_URL", "POSTGRES_URL"], ["_DATABASE_URL", "_POSTGRES_URL", "DATABASE_URL_UNPOOLED"],
                         lambda v: v.startswith(("postgres://", "postgresql://")))
BLOB_TOKEN = _find_env(["BLOB_READ_WRITE_TOKEN"], ["_READ_WRITE_TOKEN"], lambda v: v.startswith("vercel_blob_rw_"))
# Nouveau mode Vercel Blob : pas de clé secrète, le site s'identifie avec son jeton OIDC Vercel
BLOB_STORE_ID = re.sub(r"^store_", "", (os.environ.get("BLOB_STORE_ID") or "").strip())
BLOB_API = "https://vercel.com/api/blob"
BLOB_API_VERSION = "13"
ADMIN_UI_VERSION = 3  # à augmenter quand l'envoi de fichiers de admin.html change
BLOB_MODE = "rw" if BLOB_TOKEN else ("oidc" if BLOB_STORE_ID else "")
ON_VERCEL = bool(os.environ.get("VERCEL"))
MAX_LOCAL_UPLOAD = 250 * 1024 * 1024
MAX_BLOB_UPLOAD = 500 * 1024 * 1024
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".avif"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v", ".3gp"}
SESSION_TTL = 7 * 24 * 3600
ORDER_STATUSES = ["Nouvelle", "Confirmée", "En confection", "Prête", "Expédiée", "Livrée", "Annulée"]
DAKAR = timezone(timedelta(hours=0))  # le Sénégal est à GMT toute l'année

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

SCHEMA_COMMON = """
CREATE TABLE IF NOT EXISTS media (
    id {pk},
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    url TEXT NOT NULL,
    sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS orders (
    id {pk},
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
CREATE TABLE IF NOT EXISTS login_attempts (ip TEXT, at INTEGER);
"""
SCHEMA_PRODUCTS = """
CREATE TABLE IF NOT EXISTS products (
    id {pk},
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
"""


class AppError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


# --------------------------------------------------------------------------- base de données
class SQLiteDB:
    """Base locale (développement)."""
    pk = "INTEGER PRIMARY KEY AUTOINCREMENT"

    def __init__(self):
        self.path = os.path.join(DATA, "siramina.db")
        self.lock = threading.Lock()

    def _check(self):
        if ON_VERCEL:
            raise AppError("Base de données non configurée : connectez Neon au projet dans Vercel (onglet Storage), puis redéployez.", 503)
        os.makedirs(DATA, exist_ok=True)

    def query(self, sql, params=()):
        self._check()
        with self.lock:
            conn = sqlite3.connect(self.path, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                cur = conn.execute(sql, params)
                rows = [dict(r) for r in cur.fetchall()]
                conn.commit()
                return rows
            finally:
                conn.close()

    def script(self, sql):
        self._check()
        with self.lock:
            conn = sqlite3.connect(self.path)
            conn.executescript(sql)
            conn.close()


class NeonDB:
    """Postgres Neon via son API HTTP (aucune dépendance, adaptée au serverless)."""
    pk = "SERIAL PRIMARY KEY"
    INT_TYPES = {20, 21, 23}  # int8, int2, int4

    def __init__(self, url):
        self.url = url
        host = urlparse(url).hostname or ""
        # l'API HTTP de Neon : https://api.<région>.../sql (la chaîne de connexion désigne la base)
        self.endpoints = ["https://%s/sql" % re.sub(r"^[^.]+\.", "api.", host, count=1), "https://%s/sql" % host]

    def _post(self, body):
        last = None
        for i, ep in enumerate(self.endpoints):
            req = urllib.request.Request(ep, data=body, method="POST", headers={
                "Content-Type": "application/json",
                "Neon-Connection-String": self.url,
                "Neon-Raw-Text-Output": "true",
                "Neon-Array-Mode": "true",
            })
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    if i:  # le second point d'accès marche : on le garde en premier
                        self.endpoints.reverse()
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                if e.code < 500 and e.code != 404:  # erreur SQL : inutile d'essayer l'autre adresse
                    raise AppError("Erreur base de données : %s" % detail, 500)
                last = "%s %s" % (e.code, detail)
            except urllib.error.URLError as e:
                last = str(e.reason)
        raise AppError("Base de données injoignable : %s" % last, 500)

    def query(self, sql, params=()):
        n = [0]

        def repl(_):
            n[0] += 1
            return "$%d" % n[0]

        pg_sql = re.sub(r"\?", repl, sql)
        body = json.dumps({"query": pg_sql, "params": [None if p is None else str(p) if not isinstance(p, str) else p for p in params]}).encode()
        res = self._post(body)
        fields = res.get("fields") or []
        out = []
        for row in res.get("rows") or []:
            d = {}
            for f, v in zip(fields, row):
                if v is not None and f.get("dataTypeID") in self.INT_TYPES:
                    v = int(v)
                d[f["name"]] = v
            out.append(d)
        return out

    def script(self, sql):
        for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
            self.query(stmt)


DB = NeonDB(DATABASE_URL) if DATABASE_URL else SQLiteDB()
_ready = False
_ready_lock = threading.Lock()


def q(sql, params=()):
    return DB.query(sql, params)


def one(sql, params=()):
    rows = q(sql, params)
    return rows[0] if rows else None


def now_iso():
    return datetime.now(DAKAR).replace(tzinfo=None).isoformat(timespec="seconds")


def ensure_db():
    global _ready
    if _ready:
        return
    with _ready_lock:
        if _ready:
            return
        DB.script(SCHEMA_PRODUCTS.format(pk=DB.pk) + SCHEMA_COMMON.format(pk=DB.pk))
        existing = {r["key"] for r in q("SELECT key FROM settings")}
        for k, v in DEFAULT_SETTINGS.items():
            if k not in existing:
                set_setting(k, v)
        if "admin_password" not in existing:
            pwd = os.environ.get("SIRAMINA_ADMIN_PASSWORD")
            if not pwd and not ON_VERCEL:
                pwd = "siramina-" + secrets.token_hex(3)
                os.makedirs(DATA, exist_ok=True)
                with open(os.path.join(DATA, "MOT_DE_PASSE_ADMIN.txt"), "w") as f:
                    f.write("Mot de passe de l'espace admin SIRAMINA : %s\n"
                            "Changez-le dans Admin > Réglages, puis supprimez ce fichier.\n" % pwd)
                print("\n  >>> Mot de passe admin initial dans data/MOT_DE_PASSE_ADMIN.txt\n")
            if pwd:
                set_setting("admin_password", hash_password(pwd))
        if one("SELECT COUNT(*) AS n FROM products")["n"] == 0:
            seed_products()
        _ready = True


def seed_products():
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
        q("INSERT INTO products(name, category, gender, price, old_price, description, sizes, colors, custom, featured, delay, created_at)"
          " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", d + (now_iso(),))


def get_settings(include_private=False):
    s = {r["key"]: json.loads(r["value"]) for r in q("SELECT key, value FROM settings")}
    if not include_private:
        s.pop("admin_password", None)
    return s


def set_setting(key, value):
    q("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
      (key, json.dumps(value, ensure_ascii=False)))


def hash_password(pwd, salt=None):
    salt = salt or secrets.token_hex(16)
    return {"salt": salt, "hash": hashlib.pbkdf2_hmac("sha256", pwd.encode(), salt.encode(), 200000).hex()}


def check_password(pwd):
    stored = get_settings(True).get("admin_password")
    if not stored:
        raise AppError("Mot de passe admin non configuré : ajoutez la variable SIRAMINA_ADMIN_PASSWORD dans Vercel, puis redéployez.", 503)
    return hmac.compare_digest(hash_password(pwd, stored["salt"])["hash"], stored["hash"])


# ---- sessions : cookie signé (fonctionne sans mémoire partagée entre serveurs)
def session_secret():
    stored = get_settings(True).get("admin_password") or {}
    return (os.environ.get("SESSION_SECRET", "") + stored.get("hash", "")).encode()


def make_session():
    exp = str(int(time.time()) + SESSION_TTL)
    sig = hmac.new(session_secret(), exp.encode(), hashlib.sha256).hexdigest()
    return exp + "." + sig


def valid_session(tok):
    try:
        exp, sig = tok.split(".", 1)
        if int(exp) < time.time():
            return False
    except ValueError:
        return False
    good = hmac.new(session_secret(), exp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, sig)


def product_dict(p):
    p = dict(p)
    p["media"] = q("SELECT id, kind, url FROM media WHERE product_id=? ORDER BY sort, id", (p["id"],))
    p["sizes"] = [s.strip() for s in (p["sizes"] or "").split(",") if s.strip()]
    p["colors"] = [s.strip() for s in (p["colors"] or "").split(",") if s.strip()]
    for k in ("custom", "featured", "active"):
        p[k] = bool(p[k])
    return p


def products_with_media(sql, args=()):
    rows = q(sql, args)
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    media = q("SELECT id, product_id, kind, url FROM media WHERE product_id IN (%s) ORDER BY sort, id" % ",".join("?" * len(ids)), ids)
    by = {}
    for m in media:
        by.setdefault(m["product_id"], []).append({"id": m["id"], "kind": m["kind"], "url": m["url"]})
    out = []
    for r in rows:
        p = dict(r)
        p["media"] = by.get(p["id"], [])
        p["sizes"] = [s.strip() for s in (p["sizes"] or "").split(",") if s.strip()]
        p["colors"] = [s.strip() for s in (p["colors"] or "").split(",") if s.strip()]
        for k in ("custom", "featured", "active"):
            p[k] = bool(p[k])
        out.append(p)
    return out


# --------------------------------------------------------------------------- fichiers (Blob / local)
def media_kind(filename):
    ext = os.path.splitext((filename or "").lower())[1]
    if ext in IMAGE_EXT:
        return "image", ext
    if ext in VIDEO_EXT:
        return "video", ext
    return None, ext


def blob_client_token(pathname):
    """Jeton d'envoi direct navigateur -> Vercel Blob (même format que @vercel/blob)."""
    store_id = BLOB_TOKEN.split("_")[3] if BLOB_TOKEN.count("_") >= 3 else ""
    payload = base64.b64encode(json.dumps({
        "pathname": pathname,
        "allowedContentTypes": ["image/*", "video/*"],
        "maximumSizeInBytes": MAX_BLOB_UPLOAD,
        "validUntil": int((time.time() + 3600) * 1000),
        "addRandomSuffix": False,
    }).encode()).decode()
    signed = hmac.new(BLOB_TOKEN.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return "vercel_blob_client_%s_%s" % (store_id, base64.b64encode(("%s.%s" % (signed, payload)).encode()).decode())


def blob_api(path, body, oidc=None):
    """Appel à l'API Vercel Blob, avec la clé (ancien mode) ou le jeton OIDC (nouveau mode)."""
    if BLOB_MODE == "rw":
        auth, store = BLOB_TOKEN, BLOB_TOKEN.split("_")[3]
    else:
        auth, store = oidc or os.environ.get("VERCEL_OIDC_TOKEN", ""), BLOB_STORE_ID
        if not auth:
            raise AppError("Jeton OIDC Vercel absent : vérifiez que « Secure Backend Access with OIDC Federation » est activé dans Settings > Security du projet.", 503)
    req = urllib.request.Request(BLOB_API + path, method="POST", data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + auth, "x-vercel-blob-store-id": store,
        "x-api-version": BLOB_API_VERSION, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise AppError("Vercel Blob a refusé la demande (%s) : %s" % (e.code, detail), 502)


def b64url(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def blob_presign_put(signed, pathname):
    """Même calcul que presign() de @vercel/blob 2.9 pour un envoi (operation=put) sans option d'URL."""
    lines = sorted(["operation=put", "pathname=%s" % pathname], key=lambda x: x.encode())
    sig = hmac.new(signed["clientSigningToken"].encode(), "\n".join(lines).encode(), hashlib.sha256).digest()
    return {"delegationToken": signed["delegationToken"], "signature": b64url(sig), "params": {}}


def delete_file(url, oidc=None):
    if not url:
        return
    if url.startswith("/uploads/"):
        try:
            os.remove(os.path.join(UPLOADS, os.path.basename(url)))
        except OSError:
            pass
    elif BLOB_MODE and ".blob.vercel-storage.com" in url:
        try:
            blob_api("/delete", {"urls": [url]}, oidc)
        except Exception:
            pass


def valid_media_url(url):
    return bool(re.fullmatch(r"/uploads/[\w.-]+", url) or re.fullmatch(r"https://[\w.-]+\.blob\.vercel-storage\.com/[^\s\"'<>]+", url))


def to_int(v, default=0):
    try:
        return int(float(str(v).replace(" ", "").replace(",", ".")))
    except (TypeError, ValueError):
        return default


def clean(v, maxlen=500):
    return str(v if v is not None else "").strip()[:maxlen]


def truthy(v):
    return v in (True, 1, "1", "on", "true")


# --------------------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "Siramina/2.0"

    def log_message(self, fmt, *args):
        pass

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

    def read_body(self, limit=5 * 1024 * 1024):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise AppError("Envoi trop lourd")
        return self.rfile.read(n) if n else b""

    def read_json(self):
        try:
            return json.loads(self.read_body() or b"{}")
        except json.JSONDecodeError:
            raise AppError("Données invalides")

    def client_ip(self):
        fwd = self.headers.get("X-Forwarded-For") or self.headers.get("X-Real-Ip") or ""
        return fwd.split(",")[0].strip() or self.client_address[0]

    def is_admin(self):
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        tok = jar.get("siramina_admin")
        return bool(tok and valid_session(tok.value))

    def same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host")
        return urlparse(origin).netloc == host

    def cookie_flags(self):
        secure = ON_VERCEL or self.headers.get("X-Forwarded-Proto") == "https"
        return "; HttpOnly; SameSite=Strict; Path=/" + ("; Secure" if secure else "")

    # ---- fichiers statiques (mode local uniquement ; sur Vercel ils sont servis directement)
    def serve_file(self, path, cache=True):
        if not os.path.isfile(path):
            return self.error("Introuvable", 404)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes=") and size:
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b or 0))
            end = min(int(b) if (a and b) else size - 1, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        else:
            self.send_response(200)
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(max(0, end - start + 1)))
        self.send_header("Cache-Control", "public, max-age=86400" if cache else "no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(256 * 1024, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                remaining -= len(chunk)

    def do_HEAD(self):
        self.route("GET")

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        url = urlparse(self.path)
        qs = {k: v[0] for k, v in parse_qs(url.query).items()}
        path = unquote(url.path)
        if "__path" in qs:  # réécriture Vercel : /api/(.*) -> /api/index?__path=$1
            path = "/api/" + qs.pop("__path").lstrip("/")
        try:
            if path.startswith("/api/"):
                if method != "GET" and not self.same_origin():
                    return self.error("Origine refusée", 403)
                if path.rstrip("/") == "/api/health":
                    return self.health()
                ensure_db()
                return self.api(method, path[4:].rstrip("/") or "/", qs)
            if method != "GET":
                return self.error("Méthode non autorisée", 405)
            if path.startswith("/uploads/"):
                return self.serve_file(os.path.join(UPLOADS, os.path.basename(path)))
            if path in ("/admin", "/admin/"):
                return self.serve_file(os.path.join(PUBLIC, "admin.html"), cache=False)
            if path == "/" or not os.path.splitext(path)[1]:
                return self.serve_file(os.path.join(PUBLIC, "index.html"), cache=False)
            full = os.path.realpath(os.path.join(PUBLIC, path.lstrip("/")))
            if not full.startswith(os.path.realpath(PUBLIC) + os.sep):
                return self.error("Interdit", 403)
            return self.serve_file(full, cache=not full.endswith((".js", ".css", ".html")))
        except AppError as e:
            return self.error(str(e), e.status)
        except Exception as e:  # pragma: no cover
            import traceback
            traceback.print_exc()
            return self.error("Erreur serveur : %s" % e, 500)

    def health(self):
        info = {"vercel": ON_VERCEL, "database": "neon" if DATABASE_URL else "absente", "photos": {"rw": "blob", "oidc": "blob-oidc"}.get(BLOB_MODE, "absent"),
                "oidc_token": bool(self.headers.get("x-vercel-oidc-token") or os.environ.get("VERCEL_OIDC_TOKEN")),
                "admin_password_env": bool(os.environ.get("SIRAMINA_ADMIN_PASSWORD")),
                "env": os.environ.get("VERCEL_ENV", ""), "commit": os.environ.get("VERCEL_GIT_COMMIT_SHA", "")[:7],
                # noms seulement (jamais les valeurs) des variables liées au stockage
                "blob_vars": sorted(k for k in os.environ if "BLOB" in k.upper())}
        try:
            ensure_db()
            info["database_ok"] = True
            info["admin_password_set"] = bool(get_settings(True).get("admin_password"))
        except Exception as e:
            info["database_ok"] = False
            info["database_error"] = str(e)[:300]
        return self.send_json(info)

    # ------------------------------------------------------------------ routes API
    def api(self, method, path, qs):
        if method == "GET" and path == "/settings":
            return self.send_json(get_settings())

        if method == "GET" and path == "/products":
            sql, args = "SELECT * FROM products WHERE active=1", []
            if qs.get("category"):
                sql += " AND category=?"
                args.append(qs["category"])
            if qs.get("featured"):
                sql += " AND featured=1"
            return self.send_json(products_with_media(sql + " ORDER BY featured DESC, id DESC", args))

        m = re.fullmatch(r"/products/(\d+)", path)
        if method == "GET" and m:
            r = one("SELECT * FROM products WHERE id=? AND active=1", (int(m.group(1)),))
            if not r:
                return self.error("Article introuvable", 404)
            return self.send_json(product_dict(r))

        if method == "POST" and path == "/orders":
            return self.create_order(self.read_json())

        if method == "GET" and path == "/orders/track":
            num = clean(qs.get("number"), 30).upper()
            phone = re.sub(r"\D", "", qs.get("phone", ""))[-8:]
            r = one("SELECT * FROM orders WHERE number=?", (num,))
            if not r or len(phone) < 8 or not re.sub(r"\D", "", r["phone"] or "").endswith(phone):
                return self.error("Aucune commande trouvée avec ce numéro et ce téléphone.", 404)
            r["items"] = json.loads(r["items"])
            for k in ("email", "address", "admin_note"):
                r.pop(k, None)
            r["statuses"] = ORDER_STATUSES
            return self.send_json(r)

        if method == "POST" and path == "/admin/login":
            ip, now = self.client_ip(), int(time.time())
            q("DELETE FROM login_attempts WHERE at < ?", (now - 900,))
            if one("SELECT COUNT(*) AS n FROM login_attempts WHERE ip=?", (ip,))["n"] >= 8:
                return self.error("Trop d'essais. Réessayez dans 15 minutes.", 429)
            if not check_password(str(self.read_json().get("password", ""))):
                q("INSERT INTO login_attempts(ip, at) VALUES (?, ?)", (ip, now))
                return self.error("Mot de passe incorrect", 401)
            q("DELETE FROM login_attempts WHERE ip=?", (ip,))
            return self.send_json({"ok": True}, headers={
                "Set-Cookie": "siramina_admin=%s%s; Max-Age=%d" % (make_session(), self.cookie_flags(), SESSION_TTL)})

        if path == "/admin/logout":
            return self.send_json({"ok": True}, headers={"Set-Cookie": "siramina_admin=%s; Max-Age=0" % self.cookie_flags()})

        if path.startswith("/admin/"):
            if not self.is_admin():
                return self.error("Veuillez vous connecter", 401)
            return self.admin_api(method, path[6:], qs)

        return self.error("Route inconnue", 404)

    def create_order(self, d):
        s = get_settings()
        name, phone = clean(d.get("name"), 120), clean(d.get("phone"), 40)
        if len(name) < 2:
            raise AppError("Merci d'indiquer votre nom.")
        if len(re.sub(r"\D", "", phone)) < 8:
            raise AppError("Merci d'indiquer un numéro de téléphone valide.")
        zone = next((z for z in s["zones"] if z["id"] == d.get("zone")), None)
        if not zone:
            raise AppError("Merci de choisir un mode de livraison.")
        pay = next((p for p in s["payments"] if p["id"] == d.get("payment")), None)
        if not pay:
            raise AppError("Merci de choisir un moyen de paiement.")
        if pay.get("cod_only") and not zone.get("cod"):
            raise AppError("Le paiement à la livraison n'est disponible qu'au Sénégal.")
        raw = d.get("items") or []
        if not isinstance(raw, list) or not raw or len(raw) > 50:
            raise AppError("Votre panier est vide.")
        items, subtotal = [], 0
        for it in raw:
            r = one("SELECT * FROM products WHERE id=? AND active=1", (to_int(it.get("id")),))
            if not r:
                raise AppError("Un article de votre panier n'est plus disponible.")
            qty = max(1, min(20, to_int(it.get("qty"), 1)))
            meas = it.get("measurements") or {}
            items.append({
                "id": r["id"], "name": r["name"], "price": r["price"], "qty": qty,
                "size": clean(it.get("size"), 30), "color": clean(it.get("color"), 40), "fit": clean(it.get("fit"), 40),
                "measurements": {clean(k, 40): clean(v, 30) for k, v in list(meas.items())[:15]} if isinstance(meas, dict) else {},
            })
            subtotal += r["price"] * qty
        total = subtotal + int(zone["fee"])
        stamp = now_iso()
        row = one(
            "INSERT INTO orders(name, phone, email, country, city, address, zone, zone_label, delivery_fee, payment,"
            " payment_label, notes, items, subtotal, total, currency, status, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
            (name, phone, clean(d.get("email"), 120), clean(d.get("country"), 60), clean(d.get("city"), 80),
             clean(d.get("address"), 300), zone["id"], zone["label"], int(zone["fee"]), pay["id"], pay["label"],
             clean(d.get("notes"), 1000), json.dumps(items, ensure_ascii=False), subtotal, total,
             clean(d.get("currency"), 5) or "XOF", "Nouvelle", stamp, stamp))
        number = "SIR-%s%03d" % (datetime.now(DAKAR).strftime("%y%m"), row["id"])
        q("UPDATE orders SET number=? WHERE id=?", (number, row["id"]))
        return self.send_json({"ok": True, "number": number, "total": total, "subtotal": subtotal,
                               "delivery_fee": zone["fee"], "payment": pay, "zone": zone, "items": items}, 201)

    # ------------------------------------------------------------------ admin
    def admin_api(self, method, path, qs):
        if method == "GET" and path == "/me":
            return self.send_json({"ok": True, "storage": BLOB_MODE or "local"})

        if method == "GET" and path == "/stats":
            n = lambda sql: list(one(sql).values())[0]
            return self.send_json({
                "products": n("SELECT COUNT(*) AS n FROM products"),
                "new_orders": n("SELECT COUNT(*) AS n FROM orders WHERE status='Nouvelle'"),
                "orders": n("SELECT COUNT(*) AS n FROM orders"),
                "revenue": to_int(n("SELECT COALESCE(SUM(total),0) AS n FROM orders WHERE status NOT IN ('Annulée','Nouvelle')")),
                "in_progress": n("SELECT COUNT(*) AS n FROM orders WHERE status IN ('Confirmée','En confection','Prête','Expédiée')"),
            })

        # -- envoi de fichiers : étape 1, obtenir l'autorisation
        if method == "POST" and path == "/upload-token":
            d = self.read_json()
            kind, ext = media_kind(d.get("filename"))
            if not kind:
                raise AppError("Format non accepté : envoyez une photo (jpg, png, webp, heic) ou une vidéo (mp4, mov, webm).")
            pathname = "produits/%s-%s%s" % (int(time.time()), secrets.token_hex(6), ext)
            if not str(d.get("ui") or "").isdigit() or int(d["ui"]) < ADMIN_UI_VERSION:
                raise AppError("La page d'administration a été mise à jour : rechargez la page puis réessayez.", 409)
            if BLOB_MODE == "rw":
                return self.send_json({"mode": "blob", "pathname": pathname, "kind": kind, "token": blob_client_token(pathname)})
            if BLOB_MODE == "oidc":
                return self.send_json({"mode": "blob-oidc", "pathname": pathname, "kind": kind})
            if ON_VERCEL:
                raise AppError("Stockage des photos non configuré : connectez Vercel Blob au projet.", 503)
            return self.send_json({"mode": "local", "kind": kind, "name": os.path.basename(pathname)})

        # -- envoi local (développement) : corps brut du fichier
        m = re.fullmatch(r"/upload/([\w.-]+)", path)
        # -- nouveau mode Blob : l'outil d'envoi du navigateur demande une URL pré-signée
        if method == "POST" and path == "/blob-upload" and BLOB_MODE == "oidc":
            d = self.read_json()
            pathname = clean((d.get("payload") or {}).get("pathname"), 200)
            if d.get("type") != "blob.generate-presigned-url" or not re.fullmatch(r"produits/\d+-[0-9a-f]{12}\.[a-z0-9]{2,5}", pathname) \
                    or not media_kind(pathname)[0]:
                raise AppError("Demande d'envoi invalide")
            signed = blob_api("/signed-token", {
                "pathname": pathname, "operations": ["put"],
                "validUntil": int((time.time() + 3600) * 1000),
                "maximumSizeInBytes": MAX_BLOB_UPLOAD, "allowedContentTypes": ["image/*", "video/*"],
            }, self.headers.get("x-vercel-oidc-token"))
            if not signed.get("clientSigningToken") or not signed.get("delegationToken"):
                raise AppError("Réponse inattendue de Vercel Blob", 502)
            return self.send_json({"type": "blob.generate-presigned-url", "presignedUrlPayload": blob_presign_put(signed, pathname)})

        if method == "POST" and m and not BLOB_MODE and not ON_VERCEL:
            kind, _ = media_kind(m.group(1))
            if not kind:
                raise AppError("Format non accepté")
            os.makedirs(UPLOADS, exist_ok=True)
            with open(os.path.join(UPLOADS, m.group(1)), "wb") as f:
                f.write(self.read_body(MAX_LOCAL_UPLOAD))
            return self.send_json({"url": "/uploads/" + m.group(1), "kind": kind})

        if method == "GET" and path == "/products":
            return self.send_json(products_with_media("SELECT * FROM products ORDER BY id DESC"))

        m = re.fullmatch(r"/products(?:/(\d+))?", path)
        if method == "POST" and m:
            return self.save_product(m.group(1), self.read_json())
        if method == "DELETE" and m and m.group(1):
            pid = int(m.group(1))
            urls = [r["url"] for r in q("SELECT url FROM media WHERE product_id=?", (pid,))]
            q("DELETE FROM media WHERE product_id=?", (pid,))
            q("DELETE FROM products WHERE id=?", (pid,))
            for u in urls:
                delete_file(u, self.headers.get("x-vercel-oidc-token"))
            return self.send_json({"ok": True})

        m = re.fullmatch(r"/media/(\d+)", path)
        if method == "DELETE" and m:
            r = one("SELECT url FROM media WHERE id=?", (int(m.group(1)),))
            q("DELETE FROM media WHERE id=?", (int(m.group(1)),))
            if r:
                delete_file(r["url"], self.headers.get("x-vercel-oidc-token"))
            return self.send_json({"ok": True})
        m = re.fullmatch(r"/media/(\d+)/first", path)
        if method == "POST" and m:
            r = one("SELECT product_id FROM media WHERE id=?", (int(m.group(1)),))
            if r:
                q("UPDATE media SET sort=sort+1 WHERE product_id=?", (r["product_id"],))
                q("UPDATE media SET sort=0 WHERE id=?", (int(m.group(1)),))
            return self.send_json({"ok": True})

        if method == "GET" and path == "/orders":
            sql, args = "SELECT * FROM orders", []
            if qs.get("status"):
                sql += " WHERE status=?"
                args.append(qs["status"])
            rows = q(sql + " ORDER BY id DESC LIMIT 500", args)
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
                q("UPDATE orders SET %s, updated_at=? WHERE id=?" % ", ".join(sets), args + [now_iso(), int(m.group(1))])
            return self.send_json({"ok": True})
        if method == "DELETE" and m:
            q("DELETE FROM orders WHERE id=?", (int(m.group(1)),))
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
            # la signature des sessions change : on renvoie un cookie neuf pour rester connecté
            return self.send_json({"ok": True}, headers={
                "Set-Cookie": "siramina_admin=%s%s; Max-Age=%d" % (make_session(), self.cookie_flags(), SESSION_TTL)})

        return self.error("Route inconnue", 404)

    def save_product(self, pid, d):
        name = clean(d.get("name"), 150)
        if not name:
            raise AppError("Le nom de l'article est obligatoire")
        vals = (
            name, clean(d.get("category"), 80), clean(d.get("gender"), 20) or "Mixte",
            to_int(d.get("price")), to_int(d.get("old_price"), 0) or None,
            clean(d.get("description"), 4000), clean(d.get("sizes"), 300), clean(d.get("colors"), 300),
            1 if truthy(d.get("custom")) else 0, 1 if truthy(d.get("featured")) else 0,
            1 if truthy(d.get("active", True)) else 0, clean(d.get("delay"), 60),
        )
        if pid:
            pid = int(pid)
            if not one("SELECT id FROM products WHERE id=?", (pid,)):
                return self.error("Article introuvable", 404)
            q("UPDATE products SET name=?, category=?, gender=?, price=?, old_price=?, description=?, sizes=?,"
              " colors=?, custom=?, featured=?, active=?, delay=? WHERE id=?", vals + (pid,))
        else:
            pid = one("INSERT INTO products(name, category, gender, price, old_price, description, sizes, colors,"
                      " custom, featured, active, delay, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
                      vals + (now_iso(),))["id"]
        start = to_int(one("SELECT COALESCE(MAX(sort), -1) + 1 AS n FROM media WHERE product_id=?", (pid,))["n"])
        for i, m in enumerate((d.get("new_media") or [])[:40]):
            url, kind = clean(m.get("url"), 1000), m.get("kind")
            if kind in ("image", "video") and valid_media_url(url):
                q("INSERT INTO media(product_id, kind, url, sort) VALUES (?,?,?,?)", (pid, kind, url, start + i))
        return self.send_json({"ok": True, "product": product_dict(one("SELECT * FROM products WHERE id=?", (pid,)))})


# Point d'entrée Vercel (runtime Python)
handler = Handler
