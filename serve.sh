#!/bin/zsh
PORT=${1:-8800}
DIR="$(cd "$(dirname "$0")" && pwd)"
pkill -f "serve.py $PORT" 2>/dev/null
pkill -f "http.server $PORT" 2>/dev/null
exec /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 "$DIR/pipeline/serve.py" "$PORT"
