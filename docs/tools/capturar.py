"""
Gera os prints do README com dados fictícios.

Sobe o app numa porta livre com um banco temporário (os dados de exemplo da
Casa Roma), abre as telas no Chromium e salva em docs/prints/.

    pip install playwright && playwright install chromium
    python docs/tools/capturar.py
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
SAIDA = RAIZ / "docs" / "prints"
ADMIN = ("admin", "admin-prints")
CLIENTE = ("ana@exemplo.com", "demo1234")

# (arquivo, caminho, tema, login, largura, altura, ações antes do print)
TELAS = [
    ("cardapio-claro", "/", "light", None, 1280, 800, []),
    ("cardapio-escuro", "/", "dark", None, 1280, 800, []),
    ("celular-cardapio", "/", "light", None, 390, 844, []),
    ("login-escuro", "/auth", "dark", None, 1280, 800, []),
    ("celular-convite", "/", "light", None, 390, 844, [("clicar", ".prato.destaque .btn-vidro.cta")]),
    ("sacola-escuro", "/", "dark", CLIENTE, 1280, 800, [("clicar", ".grade .btn-vidro.cta"), ("ir", "/carrinho")]),
    ("celular-pedido", "/meus_pedidos", "light", CLIENTE, 390, 844, [("clicar", ".pedido .btn-vidro")]),
    ("admin-pedidos-escuro", "/admin/pedidos", "dark", ADMIN, 1280, 800, []),
    ("admin-relatorios", "/relatorio", "light", ADMIN, 1280, 800, []),
    ("admin-balcao-escuro", "/express", "dark", ADMIN, 1280, 800, []),
    ("admin-cardapio", "/admin", "light", ADMIN, 1280, 800, []),
    ("swagger", "/docs", "light", None, 1280, 800, []),
]


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def subir_app(pasta: Path, porta: int) -> subprocess.Popen:
    env = {
        **os.environ,
        "DATABASE_PATH": str(pasta / "prints.db"),
        "UPLOAD_FOLDER": str(pasta / "uploads" / "imagens"),
        "ADMIN_USER": ADMIN[0],
        "ADMIN_PASSWORD": ADMIN[1],
        "SECRET_KEY": "prints",
        "DADOS_EXEMPLO": "true",
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(porta)],
        cwd=RAIZ, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{porta}/saude", timeout=1)
            return proc
        except OSError:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("O app não subiu a tempo")


def capturar(base: str, preparar_contexto=None) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        for nome, caminho, tema, login, largura, altura, acoes in TELAS:
            ctx = navegador.new_context(viewport={"width": largura, "height": altura}, device_scale_factor=2)
            if preparar_contexto:
                preparar_contexto(ctx)
            ctx.add_init_script(f"try {{ localStorage.setItem('tema', '{tema}') }} catch (e) {{}}")
            pagina = ctx.new_page()
            if login:
                pagina.goto(base + "/auth")
                pagina.fill("#login-usuario", login[0])
                pagina.fill("#login-senha", login[1])
                pagina.click("#painel-login button[type=submit]")
                pagina.wait_for_load_state()
            pagina.goto(base + caminho)
            pagina.wait_for_timeout(800)
            for acao, alvo in acoes:
                if acao == "clicar":
                    pagina.click(alvo)
                else:
                    pagina.goto(base + alvo)
                pagina.wait_for_timeout(800)
            # Os avisos de "login bem-sucedido" não entram no print
            pagina.evaluate("document.querySelectorAll('.avisos').forEach(a => a.remove())")
            pagina.screenshot(path=str(SAIDA / f"{nome}.jpg"), type="jpeg", quality=86)
            print("ok", nome)
            ctx.close()
        navegador.close()


def main(preparar_contexto=None) -> None:
    porta = porta_livre()
    with tempfile.TemporaryDirectory() as pasta:
        proc = subir_app(Path(pasta), porta)
        try:
            capturar(f"http://127.0.0.1:{porta}", preparar_contexto)
        finally:
            proc.terminate()


if __name__ == "__main__":
    main()
