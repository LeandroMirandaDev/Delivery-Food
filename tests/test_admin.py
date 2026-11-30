from conftest import entrar_admin


def test_paginas_do_admin_exigem_login(cliente):
    for caminho in ["/admin", "/admin/pedidos", "/relatorio", "/admin/info", "/express", "/mostrar_qrcode"]:
        r = cliente.get(caminho, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/auth", caminho


def test_api_do_admin_responde_401_sem_login(cliente):
    r = cliente.post("/express/novo_pedido", data={"nome_cliente": "X", "itens": "Pastel:1:5"})
    assert r.status_code == 401 and r.json() == {"error": "Não autorizado"}


def test_paginas_do_admin_abrem(cliente):
    entrar_admin(cliente)
    for caminho in ["/admin", "/admin?categoria=bebidas", "/admin/pedidos", "/relatorio",
                    "/admin/info", "/express", "/mostrar_qrcode"]:
        assert cliente.get(caminho).status_code == 200, caminho


def test_mudar_status_de_pedido(cliente, db):
    entrar_admin(cliente)
    pedido = db.execute("SELECT id FROM pedidos WHERE metodo_pagamento != 'express' LIMIT 1").fetchone()["id"]
    cliente.post(f"/atualizar_status/{pedido}", data={"status": "saiu_entrega"})
    assert db.execute("SELECT status FROM pedidos WHERE id = ?", (pedido,)).fetchone()["status"] == "saiu_entrega"
    cliente.post(f"/atualizar_status/{pedido}", data={"status": "inventado"})
    assert db.execute("SELECT status FROM pedidos WHERE id = ?", (pedido,)).fetchone()["status"] == "saiu_entrega"


def test_balcao_do_pedido_a_entrega(cliente):
    entrar_admin(cliente)
    r = cliente.post("/express/novo_pedido", data={
        "nome_cliente": "Paula", "itens": "Pastel:2:7,50;Suco:1:6", "total": "21,00", "observacoes": "sem gelo",
    })
    assert r.status_code == 200
    pedido = r.json()["pedido_id"]

    detalhes = cliente.get(f"/express/detalhes/{pedido}").json()
    assert detalhes["pedido"]["status"] == "preparando" and len(detalhes["itens"]) == 2

    cliente.post(f"/express/atualizar_status/{pedido}", data={"status": "pronto"})
    nomes_tv = [p["cliente_nome"] for p in cliente.get("/express/auto_refresh").json()]
    assert "Paula" in nomes_tv

    cliente.post(f"/express/finalizar/{pedido}")
    assert cliente.get(f"/express/detalhes/{pedido}").json()["pedido"]["status"] == "entregue"


def test_cadastrar_e_excluir_prato(cliente, db):
    entrar_admin(cliente)
    cliente.post("/adicionar_prato", data={
        "nome": "Tiramisù", "descricao": "Clássico italiano", "preco": "19.90", "categoria": "sobremesas",
    }, files={"imagem": ("", b"", "application/octet-stream")})
    prato = db.execute("SELECT id FROM pratos WHERE nome = 'Tiramisù'").fetchone()
    assert prato is not None
    cliente.get(f"/excluir_prato/{prato['id']}")
    assert db.execute("SELECT 1 FROM pratos WHERE id = ?", (prato["id"],)).fetchone() is None
