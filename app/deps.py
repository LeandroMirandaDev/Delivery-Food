"""Dependências de autenticação (substituem os `if not session.get(...)` repetidos)."""
from fastapi import Request

from .web import build_url, flash


class RedirectRequired(Exception):
    """Lançada por dependências de páginas HTML; vira um redirect no handler global."""

    def __init__(self, url: str):
        self.url = url


class ApiError(Exception):
    """Lançada por rotas JSON; vira {"error": ...} mantendo o formato que o JS espera."""

    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code


def admin_page(request: Request) -> None:
    if not request.session.get("admin"):
        raise RedirectRequired(build_url(request, "auth"))


def admin_api(request: Request) -> None:
    if not request.session.get("admin"):
        raise ApiError("Não autorizado", 401)


def cliente_page(request: Request) -> int:
    if not request.session.get("cliente_logado"):
        flash(request, "Você precisa estar logado", "error")
        raise RedirectRequired(build_url(request, "auth"))
    return request.session["user_id"]


def cliente_api(request: Request) -> int:
    if not request.session.get("cliente_logado"):
        raise ApiError("Não autorizado", 401)
    return request.session["user_id"]
