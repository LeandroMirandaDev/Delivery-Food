"""
Cada teste roda com um banco SQLite novo, numa pasta temporária,
já com os dados de exemplo da Casa Roma.
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

PASTA = Path(tempfile.mkdtemp(prefix="cardapio-testes-"))
os.environ.update(
    DATABASE_PATH=str(PASTA / "teste.db"),
    UPLOAD_FOLDER=str(PASTA / "uploads" / "imagens"),
    ADMIN_USER="admin",
    ADMIN_PASSWORD="senha-de-teste",
    SECRET_KEY="chave-de-teste",
    DADOS_EXEMPLO="true",
    DEBUG="false",
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def cliente():
    settings.database_path.unlink(missing_ok=True)
    with TestClient(app) as c:  # o lifespan recria as tabelas e os dados de exemplo
        yield c


@pytest.fixture
def db():
    import sqlite3

    conn = sqlite3.connect(settings.database_path)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


def entrar(c: TestClient, usuario: str, senha: str):
    return c.post("/auth", data={"usuario": usuario, "senha": senha}, follow_redirects=False)


def entrar_admin(c: TestClient):
    return entrar(c, "admin", "senha-de-teste")
