"""Pedidos do cliente: acompanhar, listar e confirmar recebimento."""
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from ..config import CATEGORIAS
from ..database import get_db
from ..deps import cliente_page
from ..services.pratos import obter_prato_por_id
from ..web import flash, redirect_to, render

router = APIRouter(tags=["pedidos"])
DB = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("/acompanhar_pedido/{pedido_id}")
def acompanhar_pedido(request: Request, db: DB, pedido_id: int, recebido: int = 0):
    pedido = db.execute(
        """SELECT p.*, u.nome AS cliente_nome
           FROM pedidos p LEFT JOIN usuarios u ON p.cliente_id = u.id
           WHERE p.id = ?""",
        (pedido_id,),
    ).fetchone()
    dono = bool(pedido) and request.session.get("user_id") == pedido["cliente_id"]
    if not pedido or not (dono or request.session.get("admin")):
        # Só o próprio cliente (ou o admin) vê o pedido
        flash(request, "Pedido não encontrado", "error")
        return redirect_to(request, "cardapio")

    itens = db.execute(
        """SELECT ip.*, pr.nome AS prato_nome, pr.imagem AS prato_imagem
           FROM itens_pedido ip JOIN pratos pr ON ip.prato_id = pr.id
           WHERE ip.pedido_id = ?""",
        (pedido_id,),
    ).fetchall()

    pedido_dict = {k: pedido[k] for k in
                   ("id", "cliente_nome", "data", "status", "total", "frete", "metodo_pagamento")}
    pedido_dict["itens"] = [dict(i) for i in itens]
    return render(
        request,
        "acompanhar_pedido.html",
        pedido=pedido_dict,
        dono=dono,
        recem_entregue=bool(recebido) and dono and pedido["status"] == "entregue",
    )


@router.get("/meus_pedidos")
def meus_pedidos(request: Request, db: DB, user_id: Annotated[int, Depends(cliente_page)]):
    pedidos = db.execute(
        "SELECT * FROM pedidos WHERE cliente_id = ? ORDER BY data DESC", (user_id,)
    ).fetchall()
    return render(request, "meus_pedidos.html", pedidos=[dict(p) for p in pedidos])


@router.post("/confirmar_recebimento/{pedido_id}")
def confirmar_recebimento(
    request: Request, db: DB, pedido_id: int, user_id: Annotated[int, Depends(cliente_page)]
):
    pedido = db.execute(
        "SELECT * FROM pedidos WHERE id = ? AND cliente_id = ?", (pedido_id, user_id)
    ).fetchone()
    if not pedido:
        flash(request, "Pedido não encontrado", "error")
        return redirect_to(request, "cardapio")

    if pedido["status"] != "saiu_entrega":
        flash(request, "Aguardando pedido sair para entrega", "info")
        return redirect_to(request, "acompanhar_pedido", pedido_id=pedido_id)

    db.execute("UPDATE pedidos SET status = 'entregue' WHERE id = ?", (pedido_id,))
    db.commit()
    # ?recebido=1 abre o modal "Bom apetite!" na página do pedido
    return redirect_to(request, "acompanhar_pedido", pedido_id=pedido_id, recebido=1)


@router.post("/pedir_novamente/{pedido_id}")
def pedir_novamente(
    request: Request, db: DB, pedido_id: int, user_id: Annotated[int, Depends(cliente_page)]
):
    """Coloca na sacola os mesmos pratos de um pedido anterior (que ainda estejam no cardápio)."""
    itens = db.execute(
        """SELECT ip.prato_id, ip.quantidade
           FROM itens_pedido ip JOIN pedidos p ON ip.pedido_id = p.id
           WHERE p.id = ? AND p.cliente_id = ?""",
        (pedido_id, user_id),
    ).fetchall()

    carrinho = request.session.get("carrinho", {})
    adicionados, fora_do_cardapio = 0, 0
    for item in itens:
        prato = obter_prato_por_id(db, item["prato_id"])
        if not prato or prato["categoria"] not in CATEGORIAS:
            fora_do_cardapio += 1
            continue
        chave = str(prato["id"])
        if chave in carrinho:
            carrinho[chave]["quantidade"] += item["quantidade"]
        else:
            carrinho[chave] = {
                "nome": prato["nome"], "preco": prato["preco"],
                "imagem": prato["imagem"], "quantidade": item["quantidade"],
            }
        adicionados += 1
    request.session["carrinho"] = carrinho

    if adicionados == 0:
        flash(request, "Os pratos desse pedido não estão mais no cardápio.", "info")
        return redirect_to(request, "cardapio")
    if fora_do_cardapio:
        flash(request, "Alguns pratos saíram do cardápio e ficaram de fora da sacola.", "info")
    else:
        flash(request, "Os pratos do pedido estão de volta na sacola.", "success")
    return redirect_to(request, "carrinho")
