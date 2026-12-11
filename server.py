#!/usr/bin/env python3
"""
SIRAMINA — lancer le site sur votre ordinateur (mode local).
En ligne, le site tourne sur Vercel (voir LISEZ-MOI.md) ; ce fichier n'y est pas utilisé.

    python3 server.py   ->  http://localhost:8000   (admin : /admin)
"""
import mimetypes
import os
import sys
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "api"))
from index import Handler, ensure_db  # noqa: E402

if __name__ == "__main__":
    for ext, t in ((".m4v", "video/mp4"), (".mov", "video/quicktime"), (".webp", "image/webp")):
        mimetypes.add_type(t, ext)
    ensure_db()
    port = int(os.environ.get("PORT", "8000"))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("SIRAMINA en ligne sur http://localhost:%d  —  admin : http://localhost:%d/admin" % (port, port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
