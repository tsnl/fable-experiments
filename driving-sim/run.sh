cd "$(dirname "$BASH_SOURCE[0]")"
DRIVING_SIM=$(pwd)

cd "$DRIVING_SIM/client" && npm install && npm run build
cd "$DRIVING_SIM/server" && uv sync && uv run --extra dev python -m driving_sim --host 0.0.0.0 --port 8000

