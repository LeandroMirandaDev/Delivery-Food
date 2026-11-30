"""Conexão SQLite, criação de tabelas e migrações simples."""
import logging
import sqlite3
from collections.abc import Iterator

from .config import settings

log = logging.getLogger(__name__)


def connect() -> sqlite3.Connection:
    # check_same_thread=False: o FastAPI pode abrir a conexão (dependência)
    # numa thread e usá-la na rota em outra thread do threadpool.
    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """Dependência do FastAPI: uma conexão por requisição, sempre fechada no fim."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def init_db() -> None:
    conn = connect()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            senha TEXT NOT NULL,
            cep TEXT, rua TEXT, numero TEXT, complemento TEXT,
            bairro TEXT, cidade TEXT, estado TEXT,
            latitude REAL, longitude REAL
        );
        CREATE TABLE IF NOT EXISTS restaurante_info (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            descricao TEXT NOT NULL,
            endereco TEXT NOT NULL,
            telefone TEXT,
            email TEXT,
            latitude REAL,
            longitude REAL,
            data_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS pratos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            descricao TEXT NOT NULL,
            preco REAL NOT NULL,
            imagem TEXT,
            categoria TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS pedidos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER,
            data TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'pendente',
            total REAL NOT NULL,
            frete REAL DEFAULT 0,
            metodo_pagamento TEXT,
            FOREIGN KEY (cliente_id) REFERENCES usuarios(id)
        );
        CREATE TABLE IF NOT EXISTS itens_pedido (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pedido_id INTEGER NOT NULL,
            prato_id INTEGER NOT NULL,
            quantidade INTEGER NOT NULL,
            preco_unitario REAL NOT NULL,
            FOREIGN KEY (pedido_id) REFERENCES pedidos(id),
            FOREIGN KEY (prato_id) REFERENCES pratos(id)
        );
        """
    )
    conn.commit()
    conn.close()


def _add_missing_columns(cur: sqlite3.Cursor, table: str, columns: dict[str, str]) -> None:
    cur.execute(f"PRAGMA table_info({table})")
    existentes = {col[1] for col in cur.fetchall()}
    for nome, tipo in columns.items():
        if nome not in existentes:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {nome} {tipo}")
            log.info("Coluna %s adicionada à tabela %s", nome, table)


def migrate_database() -> None:
    """Junta as antigas migrate_database() e migrate_express_observations()."""
    conn = connect()
    cur = conn.cursor()
    try:
        _add_missing_columns(
            cur,
            "usuarios",
            {
                "cep": "TEXT", "rua": "TEXT", "numero": "TEXT", "complemento": "TEXT",
                "bairro": "TEXT", "cidade": "TEXT", "estado": "TEXT",
                "latitude": "REAL", "longitude": "REAL", "telefone": "TEXT",
            },
        )
        _add_missing_columns(cur, "pedidos", {"observacoes": "TEXT", "frete": "REAL DEFAULT 0"})
        # Identidade visual (white-label): logo, cor da marca e redes sociais
        _add_missing_columns(
            cur,
            "restaurante_info",
            {"logo": "TEXT", "cor_marca": "TEXT", "instagram": "TEXT", "facebook": "TEXT", "youtube": "TEXT"},
        )
        conn.commit()
    except Exception:
        log.exception("Erro na migração")
        conn.rollback()
    finally:
        conn.close()
