"""
Camada de compatibilidade com o jeito Flask de trabalhar:
templates Jinja2, flash(), url_for() aceitando query params e 'static',
redirect() e o antigo context_processor.

Assim os templates antigos funcionam quase sem alteração.
"""
from datetime import datetime
from itertools import combinations
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from starlette.routing import NoMatchFound

from .config import BASE_DIR, INFO_PADRAO, settings
from .database import connect

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# ---------- url_for compatível com Flask ----------
def _versao_estatico(arquivo: str) -> int:
    """Data de modificação do arquivo: o navegador só reaproveita o cache enquanto ele não mudar."""
    try:
        return int((BASE_DIR / "static" / arquivo).stat().st_mtime)
    except OSError:
        return 0



def _resolver_rota(request: Request, name: str, kwargs: dict) -> tuple[str, dict]:
    """
    No Flask, url_for('admin', categoria='x') coloca o que não é parâmetro de rota na query string.
    O Starlette não faz isso, então testamos qual subconjunto dos kwargs são parâmetros de caminho
    (do maior para o menor) e o resto vira query string. Não depende da estrutura interna do roteador.
    """
    chaves = list(kwargs)
    for tamanho in range(len(chaves), -1, -1):
        for subset in combinations(chaves, tamanho):
            try:
                path = request.app.url_path_for(name, **{k: kwargs[k] for k in subset})
            except NoMatchFound:
                continue
            return str(path), {k: v for k, v in kwargs.items() if k not in subset}
    raise NoMatchFound(name, kwargs)


def build_url(request: Request, name: str, **kwargs) -> str:
    external = kwargs.pop("_external", False)

    if name == "static":
        arquivo = str(kwargs.pop("filename")).lstrip("/")
        path = "/static/" + arquivo
        query = kwargs
        if arquivo.endswith((".css", ".js")) and "v" not in query:
            query = {**query, "v": _versao_estatico(arquivo)}
    else:
        path, query = _resolver_rota(request, name, kwargs)

    if query:
        path += "?" + urlencode(query)
    if external:
        return str(request.base_url).rstrip("/") + path
    return path


@pass_context
def _jinja_url_for(context, name: str, **kwargs) -> str:
    return build_url(context["request"], name, **kwargs)


# ---------- flash ----------
def flash(request: Request, message: str, category: str = "message") -> None:
    request.session.setdefault("_flashes", []).append([category, message])


@pass_context
def _get_flashed_messages(context, with_categories: bool = False, category_filter=()):
    request: Request = context["request"]
    flashes = request.session.pop("_flashes", [])
    if category_filter:
        flashes = [f for f in flashes if f[0] in category_filter]
    if with_categories:
        return [tuple(f) for f in flashes]
    return [f[1] for f in flashes]


# ---------- filtros ----------
def _para_float(value):
    if isinstance(value, str):
        try:
            return float(value.replace(",", ""))
        except (ValueError, TypeError):
            return None
    return value


def pontoparavirgula(value):
    """29.90 -> 29,90"""
    if value is None:
        return ""
    num = _para_float(value)
    if isinstance(num, (int, float)):
        return f"{num:.2f}".replace(".", ",")
    return value if isinstance(value, str) else str(value)


def formatar_moeda(value):
    """29.9 -> R$ 29,90"""
    num = _para_float(value)
    if isinstance(num, (int, float)):
        # 3218.8 -> "R$ 3.218,80" (milhar com ponto, centavos com vírgula)
        return "R$ " + f"{num:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return "R$ 0,00"


MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def data_br(value, com_hora: bool = True):
    """'2025-10-07 21:12:00' -> '7 out, 21h12'"""
    if not value:
        return ""
    try:
        d = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", ""))
    except ValueError:
        return str(value)
    texto = f"{d.day} {MESES[d.month - 1]}"
    if d.year != datetime.now().year:
        texto += f" {d.year}"
    if com_hora:
        texto += f", {d.hour}h{d.minute:02d}"
    return texto


STATUS_PEDIDO = {
    "pendente": "Aguardando pagamento",
    "finalizado": "Pagamento confirmado",
    "preparando": "Na cozinha",
    "pronto": "Pronto",
    "saiu_entrega": "Saiu para entrega",
    "entregue": "Entregue",
    "cancelado": "Cancelado",
}


def status_pedido(value):
    return STATUS_PEDIDO.get(value or "", (value or "").replace("_", " ").capitalize())


templates.env.filters["data_br"] = data_br
templates.env.filters["status_pedido"] = status_pedido
templates.env.globals["url_for"] = _jinja_url_for
templates.env.globals["get_flashed_messages"] = _get_flashed_messages
templates.env.filters["pontoparavirgula"] = pontoparavirgula
templates.env.filters["formatar_moeda"] = formatar_moeda


# ---------- identidade visual (white-label) ----------
COR_MARCA_PADRAO = "#7A2E3B"


def _url_social(valor: str | None, base: str) -> str | None:
    if not valor:
        return None
    valor = valor.strip()
    if valor.startswith("http"):
        return valor
    return base + valor.lstrip("@/")


def montar_marca(info: dict) -> dict:
    """Tudo que o layout precisa para personalizar o site de cada cliente."""
    nome = info.get("nome") or "Restaurante"
    telefone = "".join(filter(str.isdigit, info.get("telefone") or ""))
    if len(telefone) in (10, 11):  # DDD + número, sem o 55
        telefone = "55" + telefone
    if len(telefone) not in (12, 13):  # número incompleto ou de exemplo: não mostra o botão
        telefone = ""
    redes = [
        ("WhatsApp", "fa-whatsapp", f"https://wa.me/{telefone}" if telefone else None),
        ("Instagram", "fa-instagram", _url_social(info.get("instagram"), "https://instagram.com/")),
        ("Facebook", "fa-facebook-f", _url_social(info.get("facebook"), "https://facebook.com/")),
        ("YouTube", "fa-youtube", _url_social(info.get("youtube"), "https://youtube.com/@")),
    ]
    return {
        "nome": nome,
        "inicial": nome.strip()[:1].upper(),
        "logo": info.get("logo"),
        "cor": info.get("cor_marca") or COR_MARCA_PADRAO,
        "redes": [{"nome": n, "icone": i, "url": u} for n, i, u in redes if u],
    }


# ---------- "context processor" ----------
def _contexto_global(request: Request) -> dict:
    session = request.session
    cliente_logado = "usuario" in session
    ctx = {
        "info": dict(INFO_PADRAO),
        "google_maps_api_key": settings.google_maps_api_key,
        "cliente_logado": cliente_logado,
        "cliente_nome": session.get("usuario", ""),
        "cliente_endereco": None,
        "usuario": None,
        "now": datetime.now(),
        "session": session,
    }
    try:
        conn = connect()
        info = conn.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
        if info:
            ctx["info"] = dict(info)
        if cliente_logado and "user_id" in session:
            usuario = conn.execute(
                "SELECT * FROM usuarios WHERE id = ?", (session["user_id"],)
            ).fetchone()
            if usuario:
                session["usuario_email"] = usuario["email"]
                ctx["cliente_endereco"] = ctx["usuario"] = dict(usuario)
        conn.close()
    except Exception as e:  # nunca derrubar a página por causa do cabeçalho
        print(f"Erro ao carregar informações do restaurante: {e}")
    ctx["marca"] = montar_marca(ctx["info"])
    return ctx


def render(request: Request, template: str, status_code: int = 200, **context):
    """Equivalente ao render_template do Flask (variáveis explícitas têm prioridade)."""
    ctx = _contexto_global(request)
    ctx.update(context)
    return templates.TemplateResponse(request, template, ctx, status_code=status_code)


def redirect(url: str) -> RedirectResponse:
    # 303 força o navegador a fazer GET depois de um POST (o 307 padrão repetiria o POST)
    return RedirectResponse(url, status_code=303)


def redirect_to(request: Request, name: str, **kwargs) -> RedirectResponse:
    return redirect(build_url(request, name, **kwargs))
