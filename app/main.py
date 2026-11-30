"""
Ponto de entrada da aplicação.

Rodar em desenvolvimento:
    uvicorn app.main:app --reload
Documentação automática da API:
    http://127.0.0.1:8000/docs
"""
import json
import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .config import BASE_DIR, settings
from .database import init_db, migrate_database
from .deps import ApiError, RedirectRequired
from .routers import admin, auth, cardapio, carrinho, debug, express, pagamento, pedidos
from .seed import popular_se_vazio

logging.basicConfig(level=logging.DEBUG if settings.debug else logging.INFO)
log = logging.getLogger("cardapio")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Substitui o antigo `with app.app_context(): init_db()...`
    init_db()
    migrate_database()
    settings.upload_folder.mkdir(parents=True, exist_ok=True)
    if settings.dados_exemplo and popular_se_vazio():
        log.info("Banco vazio: dados de exemplo da Casa Roma criados (cliente ana@exemplo.com / demo1234).")
    if settings.secret_key == "troque-esta-chave-no-env":
        log.warning("SECRET_KEY padrão em uso. Defina uma chave própria no .env antes de publicar.")
    yield


DESCRICAO = """
API do cardápio digital da **Casa Roma** (restaurante de demonstração).

A maior parte do sistema são páginas HTML; aqui aparecem só os endpoints que
respondem JSON (ou imagem) e são usados pelo JavaScript das telas.

**Autenticação:** é por sessão em cookie, a mesma do site. Para testar os
endpoints marcados como *admin* ou *cliente*, entre primeiro em
[/auth](/auth) neste mesmo navegador (admin: usuário e senha do `.env`;
cliente de exemplo: `ana@exemplo.com` / `demo1234`) e volte para esta página.
"""

TAGS = [
    {"name": "Restaurante", "description": "Informações públicas e configuração da marca."},
    {"name": "Endereço e frete", "description": "CEP, geolocalização e cálculo do frete por distância."},
    {"name": "Clientes", "description": "Dados do cliente logado."},
    {"name": "Balcão", "description": "Pedidos feitos no balcão e a tela da TV."},
    {"name": "Sistema", "description": "Verificação de funcionamento."},
]

app = FastAPI(
    title="Cardápio Digital · Casa Roma",
    version="2.0.0",
    description=DESCRICAO,
    openapi_tags=TAGS,
    lifespan=lifespan,
)

# Sessão em cookie assinado — mesmo modelo do Flask (carrinho, login, flash)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax")

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.exception_handler(RedirectRequired)
async def _redirect_handler(request: Request, exc: RedirectRequired):
    return RedirectResponse(exc.url, status_code=303)


@app.exception_handler(ApiError)
async def _api_error_handler(request: Request, exc: ApiError):
    return JSONResponse({"error": exc.message}, status_code=exc.status_code)


for module in (cardapio, auth, carrinho, pagamento, pedidos, express):
    app.include_router(module.router)
app.include_router(admin.router)
app.include_router(admin.api)

if settings.debug:
    app.include_router(debug.router)


@app.get("/saude", tags=["Sistema"], summary="Verificar se o app está no ar")
def saude():
    return {"status": "ok"}


# Swagger: só os endpoints JSON/imagem entram na documentação; as páginas HTML ficam de fora
API_DOCUMENTADA = {
    ("GET", "/api/quem_somos"): ("Restaurante", "Informações do restaurante"),
    ("POST", "/api/quem_somos"): ("Restaurante", "Atualizar informações e marca (admin)"),
    ("GET", "/verificar_coordenadas"): ("Restaurante", "Coordenadas cadastradas do restaurante"),
    ("GET", "/qrcode"): ("Restaurante", "QR Code que abre o cardápio (PNG)"),
    ("GET", "/buscar_cep/{cep}"): ("Endereço e frete", "Buscar endereço pelo CEP"),
    ("GET", "/calcular_frete"): ("Endereço e frete", "Calcular frete até uma coordenada"),
    ("POST", "/salvar_localizacao"): ("Endereço e frete", "Salvar a localização do cliente"),
    ("GET", "/api/usuario"): ("Clientes", "Dados do cliente logado (cliente)"),
    ("GET", "/express/auto_refresh"): ("Balcão", "Pedidos ativos para a tela da TV"),
    ("POST", "/express/novo_pedido"): ("Balcão", "Criar pedido de balcão (admin)"),
    ("POST", "/express/atualizar_status/{pedido_id}"): ("Balcão", "Mudar status de um pedido (admin)"),
    ("POST", "/express/finalizar/{pedido_id}"): ("Balcão", "Marcar pedido como entregue (admin)"),
    ("POST", "/express/cancelar/{pedido_id}"): ("Balcão", "Cancelar pedido (admin)"),
    ("GET", "/express/detalhes/{pedido_id}"): ("Balcão", "Detalhes e itens de um pedido (admin)"),
    ("GET", "/saude"): ("Sistema", "Verificar se o app está no ar"),
}



def _openapi_enxuto():
    """Gera o schema padrão e mantém só os endpoints de API, com tags e resumos em português."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title, version=app.version, description=app.description,
        routes=app.routes, tags=app.openapi_tags,
    )
    caminhos = {}
    for caminho, operacoes in schema.get("paths", {}).items():
        for metodo, operacao in operacoes.items():
            doc = API_DOCUMENTADA.get((metodo.upper(), caminho))
            if doc:
                operacao["tags"], operacao["summary"] = [doc[0]], doc[1]
                caminhos.setdefault(caminho, {})[metodo] = operacao
    schema["paths"] = caminhos

    # Remove os modelos que só as páginas HTML usavam
    todos = schema.get("components", {}).get("schemas", {})
    usados, pendentes = set(), [json.dumps(caminhos)]
    while pendentes:
        for nome in re.findall(r"#/components/schemas/([\w.-]+)", pendentes.pop()):
            if nome not in usados and nome in todos:
                usados.add(nome)
                pendentes.append(json.dumps(todos[nome]))
    if todos:
        schema["components"]["schemas"] = {k: v for k, v in todos.items() if k in usados}

    app.openapi_schema = schema
    return schema


app.openapi = _openapi_enxuto
