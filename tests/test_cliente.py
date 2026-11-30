from app.seed import SENHA_DEMO
from conftest import entrar


def test_paginas_publicas_abrem(cliente):
    for caminho in ["/", "/quem_somos", "/auth", "/buscar?q=feijoada", "/saude"]:
        assert cliente.get(caminho).status_code == 200, caminho
    assert "Feijoada" in cliente.get("/").text


def test_busca_sem_resultado_orienta(cliente):
    assert "Nada com esse nome por aqui" in cliente.get("/buscar?q=xyz").text


def test_cadastro_guarda_senha_com_hash(cliente, db):
    r = cliente.post("/auth", data={
        "nome": "Teste", "email": "teste@exemplo.com", "senha": "segredo123",
        "cep": "13025-000", "rua": "Rua A", "numero": "1", "complemento": "",
        "bairro": "Centro", "cidade": "Campinas", "estado": "SP",
    }, follow_redirects=False)
    assert r.status_code == 303
    senha = db.execute("SELECT senha FROM usuarios WHERE email = 'teste@exemplo.com'").fetchone()["senha"]
    assert senha.startswith("pbkdf2_sha256$") and "segredo123" not in senha
    assert entrar(cliente, "teste@exemplo.com", "segredo123").headers["location"] == "/"


def test_login_errado_nao_revela_se_email_existe(cliente):
    a = entrar(cliente, "ana@exemplo.com", "errada")
    b = entrar(cliente, "ninguem@exemplo.com", "errada")
    assert a.status_code == b.status_code == 200
    assert "E-mail ou senha incorretos" in a.text and "E-mail ou senha incorretos" in b.text


def test_senha_antiga_em_texto_puro_e_convertida_no_login(cliente, db):
    db.execute("INSERT INTO usuarios (nome, email, senha) VALUES ('Antigo', 'antigo@exemplo.com', 'abc123')")
    db.commit()
    assert entrar(cliente, "antigo@exemplo.com", "abc123").status_code == 303
    senha = db.execute("SELECT senha FROM usuarios WHERE email = 'antigo@exemplo.com'").fetchone()["senha"]
    assert senha.startswith("pbkdf2_sha256$")


def test_visitante_que_tenta_pedir_ve_convite_de_cadastro(cliente):
    html = cliente.get("/").text
    assert 'id="modalCadastro"' in html and "Puxe uma cadeira" in html


def test_pedido_do_carrinho_ao_acompanhamento(cliente, db):
    entrar(cliente, "ana@exemplo.com", SENHA_DEMO)
    assert "A mesa ainda está vazia" in cliente.get("/carrinho").text

    prato = db.execute("SELECT id FROM pratos WHERE nome = 'Feijoada'").fetchone()["id"]
    cliente.post("/adicionar_ao_carrinho", data={"prato_id": prato, "quantidade": 2})
    assert "Finalizar pedido" in cliente.get("/carrinho").text

    # Sem chave do Stripe o pagamento não abre, mas o pedido fica registrado como pendente
    cliente.post("/processar_pagamento", data={"metodo": "pix"})
    pedido = db.execute("SELECT id, status, total FROM pedidos ORDER BY id DESC LIMIT 1").fetchone()
    assert pedido["status"] == "pendente" and pedido["total"] >= 86.0

    cliente.get(f"/confirmar_pagamento/{pedido['id']}")
    assert db.execute("SELECT status FROM pedidos WHERE id = ?", (pedido["id"],)).fetchone()["status"] == "finalizado"
    assert "Pedido nº" in cliente.get(f"/acompanhar_pedido/{pedido['id']}").text


def test_cliente_nao_ve_nem_confirma_pedido_de_outro(cliente, db):
    pedido = db.execute(
        "SELECT p.id FROM pedidos p JOIN usuarios u ON u.id = p.cliente_id WHERE u.email != 'ana@exemplo.com' LIMIT 1"
    ).fetchone()["id"]
    entrar(cliente, "ana@exemplo.com", SENHA_DEMO)
    assert cliente.get(f"/acompanhar_pedido/{pedido}", follow_redirects=False).headers["location"] == "/"
    antes = db.execute("SELECT status FROM pedidos WHERE id = ?", (pedido,)).fetchone()["status"]
    cliente.get(f"/confirmar_pagamento/{pedido}")
    assert db.execute("SELECT status FROM pedidos WHERE id = ?", (pedido,)).fetchone()["status"] == antes


def test_pedir_de_novo_devolve_itens_para_a_sacola(cliente, db):
    entrar(cliente, "ana@exemplo.com", SENHA_DEMO)
    pedido = db.execute(
        "SELECT p.id FROM pedidos p JOIN usuarios u ON u.id = p.cliente_id "
        "WHERE u.email = 'ana@exemplo.com' AND p.status = 'entregue' LIMIT 1"
    ).fetchone()["id"]
    cliente.post(f"/pedir_novamente/{pedido}")
    assert "Finalizar pedido" in cliente.get("/carrinho").text
