"""Restaura reservas, visitantes e sessões: ``uv run python -m aurora.restaurar``."""

from . import db
from .config import DB_SESSOES

if __name__ == "__main__":
    for sufixo in ("", "-wal", "-shm"):
        DB_SESSOES.with_name(DB_SESSOES.name + sufixo).unlink(missing_ok=True)
    db.restaurar()
    print("Dados restaurados (reservas, visitantes e sessões).")
