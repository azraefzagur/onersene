#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  found=0
  for py in python3.12 python3.13 python3.11 python3; do
    if command -v "$py" >/dev/null && "$py" -c 'import sys; sys.exit(sys.version_info < (3,11))'; then
      "$py" -m venv .venv
      found=1
      break
    fi
  done
  if [ "$found" = 0 ]; then
    echo "Python 3.11 veya üzeri gerekli. https://www.python.org/downloads/macos/"
    exit 1
  fi
fi
.venv/bin/python -m pip install -r requirements.txt
if [ -z "${GEMINI_API_KEY:-}" ]; then
  read -r -s -p "Gemini anahtarını yapıştırıp Enter'a bas (yerel mod için boş bırak): " GEMINI_API_KEY
  echo
  export GEMINI_API_KEY
fi
if [ -z "$GEMINI_API_KEY" ]; then
  echo "Yerel mod etkin."
else
  echo "İlk önerinin altındaki Gemini etiketini kontrol et."
fi
exec .venv/bin/python server.py
