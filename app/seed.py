"""
Dados de exemplo da Casa Roma, todos fictícios.

Rodam sozinhos na primeira vez que o app sobe com o banco vazio
(DADOS_EXEMPLO=true, o padrão). Para recriar do zero:

    rm menu.db && python -m app.seed
"""
import random
import sqlite3
from datetime import datetime, timedelta

from .database import connect, init_db, migrate_database
from .services.senhas import gerar_hash

SENHA_DEMO = "demo1234"

RESTAURANTE = {
    "nome": "Casa Roma",
    "descricao": (
        "A Casa Roma nasceu na cozinha de uma família ítalo-brasileira de Campinas, onde o domingo "
        "começava cedo com o molho no fogo. Hoje a mesa é a mesma: macarronada de receita antiga, "
        "feijoada aos sábados, marmitas feitas no dia e doces caseiros. Comida sem pressa, servida "
        "como se você fosse da família."
    ),
    "endereco": "Rua das Oliveiras, 120 · Cambuí, Campinas – SP",
    "telefone": "",
    "email": "contato@casaroma.exemplo",
    "latitude": -22.8950,
    "longitude": -47.0530,
    "logo": "marca/logo.svg",
    "cor_marca": "#7A2E3B",
}

PRATOS = [
    ("Feijoada", "Com bacon, calabresa e carne seca, acompanhada de couve, farofa e torresmo sequinho.", 43.0, "feijoada.jpg", "prato_do_dia"),
    ("Macarronada à bolonhesa", "Massa fresca com molho à bolonhesa cozido devagar e parmesão.", 55.0, "macarronada.jpeg", "prato_do_dia"),
    ("Marmita P", "Arroz, feijão, um tipo de carne, farofa e salada.", 20.0, "marmita_p.jpg", "marmitas"),
    ("Marmita M", "Arroz, feijão, dois tipos de carne, farofa e salada.", 23.0, "marmita_p.jpg", "marmitas"),
    ("Marmita G", "Arroz, feijão, dois tipos de carne, farofa, salada e porção extra.", 27.0, "marmita_p.jpg", "marmitas"),
    ("Refrigerante lata", "350 ml, bem gelado.", 7.0, "coca.jpeg", "bebidas"),
    ("Suco de melancia", "Natural, feito na hora.", 12.0, "suco_melancia.jpeg", "bebidas"),
    ("Cupcake", "Bolo de chocolate recheado de morango.", 15.0, "cupcake.jpeg", "sobremesas"),
    ("Pudim", "Pudim de leite condensado com calda de caramelo.", 14.0, "pudim.jpeg", "sobremesas"),
    ("Torta de morango", "Massa amanteigada, creme e morangos frescos.", 18.0, "torta_de_morango.jpeg", "sobremesas"),
]

CLIENTES = [
    ("Ana Souza", "ana@exemplo.com", "Rua Coronel Quirino", "1050", "Cambuí"),
    ("Bruno Lima", "bruno@exemplo.com", "Avenida Júlio de Mesquita", "400", "Cambuí"),
    ("Carla Mendes", "carla@exemplo.com", "Rua Barão de Jaguara", "900", "Centro"),
    ("Diego Rocha", "diego@exemplo.com", "Avenida Norte-Sul", "1500", "Taquaral"),
    ("Elisa Prado", "elisa@exemplo.com", "Rua Maria Monteiro", "700", "Cambuí"),
]


def banco_vazio(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT COUNT(*) FROM pratos").fetchone()[0] == 0


def popular(conn: sqlite3.Connection, agora: datetime | None = None) -> None:
    agora = agora or datetime.now()
    rnd = random.Random(42)  # sempre os mesmos dados
    cur = conn.cursor()

    cur.execute("DELETE FROM restaurante_info")
    cols = ", ".join(RESTAURANTE)
    cur.execute(f"INSERT INTO restaurante_info ({cols}) VALUES ({', '.join('?' for _ in RESTAURANTE)})",
                tuple(RESTAURANTE.values()))

    pratos = []
    for nome, desc, preco, imagem, categoria in PRATOS:
        cur.execute("INSERT INTO pratos (nome, descricao, preco, imagem, categoria) VALUES (?, ?, ?, ?, ?)",
                    (nome, desc, preco, imagem, categoria))
        pratos.append((cur.lastrowid, preco, categoria))

    senha = gerar_hash(SENHA_DEMO)
    clientes = []
    for nome, email, rua, numero, bairro in CLIENTES:
        cur.execute(
            """INSERT INTO usuarios (nome, email, senha, cep, rua, numero, complemento, bairro, cidade, estado)
               VALUES (?, ?, ?, '13025-000', ?, ?, '', ?, 'Campinas', 'SP')""",
            (nome, email, senha, rua, numero, bairro),
        )
        clientes.append(cur.lastrowid)

    # Pedidos espalhados pelos últimos 10 dias, mais alguns em andamento hoje
    principais = [p for p in pratos if p[2] in ("prato_do_dia", "marmitas")]
    extras = [p for p in pratos if p[2] in ("bebidas", "sobremesas")]
    for i in range(30):
        if i < 3:  # pedidos de hoje ainda em andamento
            quando = agora - timedelta(minutes=15 + 20 * i)
            status = ["preparando", "saiu_entrega", "finalizado"][i]
        else:
            quando = agora - timedelta(days=rnd.randint(1, 9), hours=rnd.randint(0, 9), minutes=rnd.randint(0, 59))
            status = "cancelado" if rnd.random() < 0.1 else "entregue"
        itens = [(rnd.choice(principais), rnd.randint(1, 2))]
        if rnd.random() < 0.7:
            itens.append((rnd.choice(extras), rnd.randint(1, 2)))
        frete = rnd.choice([5.0, 5.0, 10.0])
        total = sum(p[1] * q for p, q in itens) + frete
        cur.execute(
            "INSERT INTO pedidos (cliente_id, data, status, total, frete, metodo_pagamento) VALUES (?, ?, ?, ?, ?, ?)",
            (clientes[0] if i < 3 else rnd.choice(clientes), quando.strftime("%Y-%m-%d %H:%M:%S"), status, total, frete,
             rnd.choice(["pix", "pix", "credito", "debito"])),
        )
        pedido_id = cur.lastrowid
        cur.executemany(
            "INSERT INTO itens_pedido (pedido_id, prato_id, quantidade, preco_unitario) VALUES (?, ?, ?, ?)",
            [(pedido_id, p[0], q, p[1]) for p, q in itens],
        )

    # Balcão: dois pedidos na cozinha e um pronto
    for nome, status, minutos in [("Rafael", "preparando", 12), ("Júlia", "preparando", 5), ("Marcos", "pronto", 20)]:
        cur.execute("INSERT INTO usuarios (nome, email, senha) VALUES (?, ?, ?)",
                    (nome, f"balcao_{nome.lower()}@balcao.local", gerar_hash(str(rnd.random()))))
        cliente = cur.lastrowid
        prato = rnd.choice(principais)
        cur.execute(
            "INSERT INTO pedidos (cliente_id, data, status, total, metodo_pagamento) VALUES (?, ?, ?, ?, 'express')",
            (cliente, (agora - timedelta(minutes=minutos)).strftime("%Y-%m-%d %H:%M:%S"), status, prato[1]),
        )
        cur.execute("INSERT INTO itens_pedido (pedido_id, prato_id, quantidade, preco_unitario) VALUES (?, ?, 1, ?)",
                    (cur.lastrowid, prato[0], prato[1]))

    conn.commit()


def popular_se_vazio() -> bool:
    conn = connect()
    try:
        if not banco_vazio(conn):
            return False
        popular(conn)
        return True
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    migrate_database()
    if popular_se_vazio():
        print(f"Dados de exemplo criados. Cliente de teste: ana@exemplo.com / {SENHA_DEMO}")
    else:
        print("O banco já tem pratos; nada foi alterado. Apague o menu.db para recriar.")
