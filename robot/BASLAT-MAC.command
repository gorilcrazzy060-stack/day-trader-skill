#!/usr/bin/env bash
# Global AI Trading — bilgisayarda yerel başlatma (Docker gerekmez)
# Kullanım:  ./baslat.sh            -> yalnızca bu bilgisayarda
#            ./baslat.sh telefon    -> aynı Wi-Fi'deki telefondan da açılır
set -e
cd "$(dirname "$0")/backend"
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
if ! command -v "$PY" >/dev/null 2>&1; then echo "Python 3.10+ bulunamadı. https://www.python.org/downloads adresinden kurun."; exit 1; fi
if [ ! -d .venv ]; then echo "İlk kurulum: sanal ortam oluşturuluyor..."; "$PY" -m venv .venv; fi
# shellcheck disable=SC1091
source .venv/bin/activate
if [ ! -f .venv/.kurulu4 ]; then echo "Paketler kuruluyor (bir kez)..."; pip install -q -r requirements-local.txt && touch .venv/.kurulu4; fi
export DATA_MODE="${DATA_MODE:-auto}"
export PORT="${PORT:-8000}"
export HOST=127.0.0.1
if [ "$1" = "telefon" ]; then
  export HOST=0.0.0.0
  IP=$( (ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}') )
  echo "Telefondan aç:  http://${IP}:${PORT}/app/   (telefon aynı Wi-Fi'de olmalı)"
fi
echo "Bu bilgisayarda: http://localhost:${PORT}/app/   (durdurmak için Ctrl+C)"
( sleep 3; (open "http://localhost:${PORT}/app/" || xdg-open "http://localhost:${PORT}/app/") >/dev/null 2>&1 ) &
exec python dev_server.py
