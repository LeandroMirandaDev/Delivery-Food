import sqlite3

from ..config import CATEGORIAS


def obter_prato_por_id(conn: sqlite3.Connection, prato_id: int) -> dict | None:
    prato = conn.execute("SELECT * FROM pratos WHERE id = ?", (prato_id,)).fetchone()
    if prato is None:
        return None
    dados = dict(prato)
    dados["preco"] = float(dados["preco"])
    return dados


def pratos_por_categoria(conn: sqlite3.Connection, termo: str | None = None) -> dict[str, list[dict]]:
    if termo:
        like = f"%{termo}%"
        rows = conn.execute(
            "SELECT * FROM pratos WHERE LOWER(nome) LIKE LOWER(?) OR LOWER(descricao) LIKE LOWER(?)",
            (like, like),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM pratos").fetchall()

    categorias: dict[str, list[dict]] = {c: [] for c in CATEGORIAS}
    for row in rows:
        if row["categoria"] in categorias:
            categorias[row["categoria"]].append(dict(row))
    return categorias
