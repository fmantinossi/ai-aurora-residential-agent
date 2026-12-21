"""Armazenamento do condomínio em SQLite.

Reservas e visitantes vivem aqui (os JSON de ``dados/`` só são o estado inicial).

Garantia 5: a exclusividade "uma reserva ativa por área e data" é um índice
UNIQUE parcial do próprio banco. Mesmo com dois processos gravando ao mesmo
tempo, o segundo INSERT falha com IntegrityError e vira uma recusa normal.
"""

import json
import sqlite3
from contextlib import contextmanager

from .config import DADOS, DB_CONDOMINIO

SCHEMA = """
CREATE TABLE IF NOT EXISTS reservas (
    codigo      TEXT PRIMARY KEY,
    apartamento TEXT NOT NULL,
    area        TEXT NOT NULL,
    data        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'ativa' CHECK (status IN ('ativa', 'cancelada'))
);
-- No instante da gravação: no máximo uma reserva ATIVA por área e data.
CREATE UNIQUE INDEX IF NOT EXISTS ux_reserva_ativa
    ON reservas (area, data) WHERE status = 'ativa';

CREATE TABLE IF NOT EXISTS visitantes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    apartamento TEXT NOT NULL,
    nome        TEXT NOT NULL,
    data        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sequencia (
    nome  TEXT PRIMARY KEY,
    valor INTEGER NOT NULL
);
"""


def _conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB_CONDOMINIO, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    return con


@contextmanager
def conexao():
    con = _conectar()
    try:
        yield con
    finally:
        con.close()


def inicializar() -> None:
    """Cria o esquema e carrega os dados iniciais se o banco estiver vazio."""
    with conexao() as con:
        con.executescript(SCHEMA)
        vazio = con.execute("SELECT COUNT(*) FROM reservas").fetchone()[0] == 0 and (
            con.execute("SELECT COUNT(*) FROM visitantes").fetchone()[0] == 0
        )
        inicio = con.execute("SELECT 1 FROM sequencia WHERE nome='reserva'").fetchone()
        if vazio and not inicio:
            _carregar_dados_iniciais(con)


def _carregar_dados_iniciais(con: sqlite3.Connection) -> None:
    reservas = json.loads((DADOS / "reservas.json").read_text(encoding="utf-8"))
    visitantes = json.loads((DADOS / "visitantes.json").read_text(encoding="utf-8"))
    con.execute("BEGIN IMMEDIATE")
    try:
        for r in reservas:
            con.execute(
                "INSERT INTO reservas (codigo, apartamento, area, data) VALUES (?,?,?,?)",
                (r["codigo"], r["apartamento"], r["area"], r["data"]),
            )
        for v in visitantes:
            con.execute(
                "INSERT INTO visitantes (apartamento, nome, data) VALUES (?,?,?)",
                (v["apartamento"], v["nome"], v["data"]),
            )
        con.execute("INSERT OR REPLACE INTO sequencia (nome, valor) VALUES ('reserva', 5000)")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def restaurar() -> None:
    """Volta reservas e visitantes ao estado dos arquivos de ``dados/``."""
    with conexao() as con:
        con.executescript(SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM reservas")
        con.execute("DELETE FROM visitantes")
        con.execute("DELETE FROM sequencia")
        con.execute("COMMIT")
        _carregar_dados_iniciais(con)


def areas() -> dict[str, dict]:
    itens = json.loads((DADOS / "areas.json").read_text(encoding="utf-8"))
    return {a["id"]: a for a in itens}


# --- Reservas -----------------------------------------------------------

def listar_reservas(apartamento: str) -> list[dict]:
    with conexao() as con:
        linhas = con.execute(
            "SELECT codigo, area, data FROM reservas "
            "WHERE apartamento=? AND status='ativa' ORDER BY data, codigo",
            (apartamento,),
        ).fetchall()
    return [dict(l) for l in linhas]


def data_ocupada(area: str, data: str) -> bool:
    """Só diz se a data está ocupada; nunca revela de quem é a reserva."""
    with conexao() as con:
        return (
            con.execute(
                "SELECT 1 FROM reservas WHERE area=? AND data=? AND status='ativa'",
                (area, data),
            ).fetchone()
            is not None
        )


def criar_reserva(apartamento: str, area: str, data: str) -> dict | None:
    """Grava a reserva. Devolve None se a data já estiver ocupada.

    A exclusividade vem do índice único parcial: se outra reserva entrou entre
    qualquer conferência e este INSERT, o banco recusa.
    """
    with conexao() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            while True:
                con.execute("UPDATE sequencia SET valor = valor + 1 WHERE nome='reserva'")
                n = con.execute("SELECT valor FROM sequencia WHERE nome='reserva'").fetchone()[0]
                codigo = f"RSV-{n}"
                # Nunca repete código de nenhuma reserva, nem cancelada.
                if not con.execute("SELECT 1 FROM reservas WHERE codigo=?", (codigo,)).fetchone():
                    break
            con.execute(
                "INSERT INTO reservas (codigo, apartamento, area, data) VALUES (?,?,?,?)",
                (codigo, apartamento, area, data),
            )
            con.execute("COMMIT")
        except sqlite3.IntegrityError:
            con.execute("ROLLBACK")
            return None
        except Exception:
            con.execute("ROLLBACK")
            raise
    return {"codigo": codigo, "area": area, "data": data}


def cancelar_reserva(apartamento: str, area: str, data: str) -> dict | None:
    """Cancela a reserva ATIVA do próprio apartamento (marca, não apaga)."""
    with conexao() as con:
        con.execute("BEGIN IMMEDIATE")
        linha = con.execute(
            "SELECT codigo FROM reservas WHERE apartamento=? AND area=? AND data=? "
            "AND status='ativa'",
            (apartamento, area, data),
        ).fetchone()
        if linha is None:
            con.execute("ROLLBACK")
            return None
        con.execute("UPDATE reservas SET status='cancelada' WHERE codigo=?", (linha["codigo"],))
        con.execute("COMMIT")
    return {"codigo": linha["codigo"], "area": area, "data": data}


# --- Visitantes ---------------------------------------------------------

def listar_visitantes(apartamento: str) -> list[dict]:
    with conexao() as con:
        linhas = con.execute(
            "SELECT nome, data FROM visitantes WHERE apartamento=? ORDER BY data, id",
            (apartamento,),
        ).fetchall()
    return [dict(l) for l in linhas]


def autorizar_visitante(apartamento: str, nome: str, data: str) -> dict:
    with conexao() as con:
        con.execute(
            "INSERT INTO visitantes (apartamento, nome, data) VALUES (?,?,?)",
            (apartamento, nome, data),
        )
    return {"nome": nome, "data": data}
