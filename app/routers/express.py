"""Sistema Express: pedidos de balcão com pagamento no local + tela pública (Smart TV)."""
import logging
import sqlite3
import secrets
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request

from ..database import get_db
from ..deps import ApiError, admin_api, admin_page
from ..services.senhas import gerar_hash
from ..web import render

router = APIRouter(prefix="/express", tags=["express"])
log = logging.getLogger(__name__)
DB = Annotated[sqlite3.Connection, Depends(get_db)]
OptForm = Annotated[str, Form()]

SQL_ATIVOS = """
    SELECT p.*, u.nome AS cliente_nome
    FROM pedidos p LEFT JOIN usuarios u ON p.cliente_id = u.id
    WHERE p.metodo_pagamento = 'express' AND p.status IN ('preparando', 'pronto')
"""
ORDEM_TELA = """
    ORDER BY CASE WHEN p.status = 'pronto' THEN 1 WHEN p.status = 'preparando' THEN 2 ELSE 3 END,
             p.data ASC
"""


def _para_float(valor: str) -> float:
    try:
        return float(valor.replace(",", "."))
    except (ValueError, TypeError, AttributeError):
        return 0.0


@router.get("", dependencies=[Depends(admin_page)])
def express(request: Request, db: DB):
    pedidos = db.execute(SQL_ATIVOS + " ORDER BY p.data DESC").fetchall()
    return render(request, "express_admin.html", pedidos=[dict(p) for p in pedidos])


@router.get("/tela_publica")
def express_tela_publica(request: Request, db: DB):
    pedidos = db.execute(SQL_ATIVOS + ORDEM_TELA).fetchall()
    return render(request, "express_publico.html", pedidos=[dict(p) for p in pedidos])


@router.get("/auto_refresh")
def express_auto_refresh(db: DB):
    pedidos = db.execute(
        """SELECT p.id, p.status, u.nome AS cliente_nome, p.data
           FROM pedidos p LEFT JOIN usuarios u ON p.cliente_id = u.id
           WHERE p.metodo_pagamento = 'express' AND p.status IN ('preparando', 'pronto')"""
        + ORDEM_TELA
    ).fetchall()
    return [dict(p) for p in pedidos]


@router.post("/novo_pedido", dependencies=[Depends(admin_api)])
def express_novo_pedido(
    db: DB,
    nome_cliente: OptForm = "",
    telefone_cliente: OptForm = "",
    observacoes: OptForm = "",
    itens: OptForm = "",
    total: OptForm = "0",
):
    """`itens` chega como "nome:quantidade:preco;nome:quantidade:preco"."""
    nome_cliente, telefone_cliente, observacoes = (
        nome_cliente.strip(), telefone_cliente.strip(), observacoes.strip()
    )
    if not nome_cliente:
        raise ApiError("Nome do cliente é obrigatório", 400)
    if not itens:
        raise ApiError("É necessário adicionar pelo menos um item", 400)

    cur = db.cursor()
    try:
        usuario = cur.execute("SELECT id FROM usuarios WHERE nome = ? LIMIT 1", (nome_cliente,)).fetchone()
        if usuario:
            user_id = usuario["id"]
            if telefone_cliente:
                cur.execute("UPDATE usuarios SET telefone = ? WHERE id = ?", (telefone_cliente, user_id))
        else:
            cur.execute(
                "INSERT INTO usuarios (nome, email, senha, telefone) VALUES (?, ?, ?, ?)",
                # Cliente de balcão não faz login: senha aleatória que ninguém conhece
                (nome_cliente, f"balcao_{time.time_ns()}@balcao.local", gerar_hash(secrets.token_urlsafe(24)), telefone_cliente),
            )
            user_id = cur.lastrowid

        cur.execute(
            """INSERT INTO pedidos (cliente_id, total, metodo_pagamento, status, observacoes)
               VALUES (?, ?, 'express', 'preparando', ?)""",
            (user_id, _para_float(total), observacoes),
        )
        pedido_id = cur.lastrowid

        processados = 0
        for item in filter(str.strip, itens.split(";")):
            partes = item.split(":")
            if len(partes) < 2 or not partes[0].strip():
                continue
            nome = partes[0].strip()
            quantidade = int(partes[1]) if partes[1].strip() else 1
            preco = _para_float(partes[2]) if len(partes) > 2 and partes[2].strip() else 0.0

            prato = cur.execute("SELECT id FROM pratos WHERE nome = ? LIMIT 1", (nome,)).fetchone()
            if prato:
                prato_id = prato["id"]
            else:
                cur.execute(
                    """INSERT INTO pratos (nome, descricao, preco, categoria, imagem)
                       VALUES (?, 'Item Express', ?, 'express', 'express.png')""",
                    (nome, preco),
                )
                prato_id = cur.lastrowid

            cur.execute(
                "INSERT INTO itens_pedido (pedido_id, prato_id, quantidade, preco_unitario) VALUES (?, ?, ?, ?)",
                (pedido_id, prato_id, quantidade, preco),
            )
            processados += 1

        if processados == 0:
            db.rollback()
            raise ApiError("Nenhum item válido foi processado", 400)

        db.commit()
        log.info("Pedido express #%s criado", pedido_id)
        return {"success": True, "pedido_id": pedido_id}
    except ApiError:
        raise
    except Exception as e:
        db.rollback()
        log.exception("Erro em express_novo_pedido")
        raise ApiError(f"Erro interno: {e}", 500)


def _mudar_status(db: sqlite3.Connection, pedido_id: int, status: str) -> dict:
    db.execute("UPDATE pedidos SET status = ? WHERE id = ?", (status, pedido_id))
    db.commit()
    return {"success": True}


@router.post("/atualizar_status/{pedido_id}", dependencies=[Depends(admin_api)])
def express_atualizar_status(db: DB, pedido_id: int, status: OptForm = ""):
    if status not in ("preparando", "pronto", "entregue"):
        raise ApiError("Status inválido", 400)
    return _mudar_status(db, pedido_id, status)


@router.post("/finalizar/{pedido_id}", dependencies=[Depends(admin_api)])
def express_finalizar_pedido(db: DB, pedido_id: int):
    return _mudar_status(db, pedido_id, "entregue")


@router.post("/cancelar/{pedido_id}", dependencies=[Depends(admin_api)])
def express_cancelar_pedido(db: DB, pedido_id: int):
    return _mudar_status(db, pedido_id, "cancelado")


@router.get("/detalhes/{pedido_id}", dependencies=[Depends(admin_api)])
def express_detalhes_pedido(db: DB, pedido_id: int):
    pedido = db.execute(
        """SELECT p.*, u.nome AS cliente_nome, u.telefone, u.email
           FROM pedidos p LEFT JOIN usuarios u ON p.cliente_id = u.id
           WHERE p.id = ?""",
        (pedido_id,),
    ).fetchone()
    if not pedido:
        raise ApiError("Pedido não encontrado", 404)

    itens = db.execute(
        """SELECT ip.*, pr.nome AS prato_nome, pr.descricao AS prato_descricao
           FROM itens_pedido ip JOIN pratos pr ON ip.prato_id = pr.id
           WHERE ip.pedido_id = ?""",
        (pedido_id,),
    ).fetchall()

    return {
        "success": True,
        "pedido": {
            "id": pedido["id"],
            "cliente_nome": pedido["cliente_nome"],
            "telefone": pedido["telefone"],
            "email": pedido["email"],
            "data": pedido["data"],
            "total": float(pedido["total"] or 0),
            "metodo_pagamento": pedido["metodo_pagamento"],
            "status": pedido["status"],
            "observacoes": pedido["observacoes"] or "",
        },
        "itens": [
            {
                "id": i["id"],
                "prato_nome": i["prato_nome"],
                "prato_descricao": i["prato_descricao"],
                "quantidade": i["quantidade"],
                "preco_unitario": float(i["preco_unitario"] or 0),
            }
            for i in itens
        ],
    }
