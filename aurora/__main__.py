"""Sobe a API: ``uv run python -m aurora``."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("aurora.api:api", host="0.0.0.0", port=8000)
