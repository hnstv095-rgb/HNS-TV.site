#!/usr/bin/env bash
# HNS TV — Mac / Linux par chalane ke liye:   bash run.sh
cd "$(dirname "$0")" || exit 1

PY=python3
command -v python3 >/dev/null 2>&1 || PY=python
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "[X] Python nahi mila — https://www.python.org/downloads/ se install karein."
  exit 1
fi

echo "[1/2] Zaroori library (Flask) install ho rahi hai..."
"$PY" -m pip install -r requirements.txt --disable-pip-version-check -q \
  || "$PY" -m pip install --user -r requirements.txt --disable-pip-version-check -q

echo "[2/2] Website chal rahi hai:  http://127.0.0.1:5000   (band karne ke liye CTRL + C)"
HNSTV_OPEN_BROWSER=1 "$PY" app.py
