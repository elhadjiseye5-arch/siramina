#!/bin/bash
# Double-cliquez sur ce fichier (Mac) pour lancer le site SIRAMINA
cd "$(dirname "$0")"
open "http://localhost:8000" &
python3 server.py
