"""Checkout: cria o pedido e encaminha para Stripe (crédito, débito ou PIX)."""
import sqlite3
from typing import Annotated

import stripe
from fastapi import APIRouter, Depends, Form, Request

from ..config import settings
from ..database import get_db
from ..web import build_url, flash, redirect, redirect_to, render

router = APIRouter(tags=["pagamento"])
DB = Annotated[sqlite3.Connection, Depends(get_db)]
stripe.api_key = settings.stripe_secret_key


@router.post("/processar_pagamento")
def processar_pagamento(request: Request, db: DB, metodo: Annotated[str | None, Form()] = None):
    session = request.session
    carrinho = session.get("carrinho")
    if not carrinho:
        flash(request, "Carrinho vazio!", "error")
        return redirect_to(request, "carrinho")

    if metodo not in ("credito", "debito", "pix"):
        flash(request, "Método de pagamento inválido", "error")
        return redirect_to(request, "carrinho")

    user_id = session.get("user_id")
    if not user_id:
        flash(request, "Você precisa estar logado", "error")
        return redirect_to(request, "auth")

    total_carrinho = sum(float(i["preco"]) * int(i["quantidade"]) for i in carrinho.values())
    frete = session.get("frete_calculado", 0)
    total_final = total_carrinho + frete

    try:
        cur = db.cursor()
        cur.execute(
            "INSERT INTO pedidos (cliente_id, total, frete, metodo_pagamento, status) VALUES (?, ?, ?, ?, 'pendente')",
            (user_id, total_final, frete, metodo),
        )
        pedido_id = cur.lastrowid
        cur.executemany(
            "INSERT INTO itens_pedido (pedido_id, prato_id, quantidade, preco_unitario) VALUES (?, ?, ?, ?)",
            [(pedido_id, int(pid), i["quantidade"], i["preco"]) for pid, i in carrinho.items()],
        )
        db.commit()
    except Exception:
        db.rollback()
        flash(request, "Erro ao processar pagamento", "error")
        return redirect_to(request, "carrinho")

    if metodo == "credito":
        return _cartao_credito(request, pedido_id, total_final)
    if metodo == "debito":
        return _cartao_debito(request, pedido_id, total_final)
    return _pix(request, pedido_id, total_final)


def _cartao_credito(request: Request, pedido_id: int, total: float):
    try:
        checkout = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[{
                "price_data": {
                    "currency": "brl",
                    "product_data": {"name": f"Pedido #{pedido_id}"},
                    "unit_amount": int(total * 100),
                },
                "quantity": 1,
            }],
            mode="payment",
            success_url=build_url(request, "confirmar_pagamento", pedido_id=pedido_id, _external=True),
            cancel_url=build_url(request, "carrinho", _external=True),
        )
        return redirect(checkout.url)
    except Exception:
        flash(request, "Erro no cartão de crédito", "error")
        return redirect_to(request, "carrinho")


def _cartao_debito(request: Request, pedido_id: int, total: float):
    try:
        intent = stripe.PaymentIntent.create(
            amount=int(total * 100), currency="brl", payment_method_types=["card"]
        )
        request.session["payment_intent_id"] = intent.id
        return render(request, "confirmar_debito.html",
                      client_secret=intent.client_secret, pedido_id=pedido_id, total=total,
                      stripe_public_key=settings.stripe_public_key)
    except Exception:
        flash(request, "Erro no débito", "error")
        return redirect_to(request, "carrinho")


def _pix(request: Request, pedido_id: int, total: float):
    try:
        intent = stripe.PaymentIntent.create(
            amount=int(total * 100), currency="brl", payment_method_types=["pix"]
        )
        request.session["payment_intent_id"] = intent.id
        request.session["pedido_pix_id"] = pedido_id
        return render(request, "pagamento_pix.html",
                      pedido_id=pedido_id, valor=total, client_secret=intent.client_secret,
                      stripe_public_key=settings.stripe_public_key)
    except Exception:
        flash(request, "Erro no PIX", "error")
        return redirect_to(request, "carrinho")


@router.get("/confirmar_pagamento/{pedido_id}")
def confirmar_pagamento(request: Request, db: DB, pedido_id: int):
    # Só o dono confirma, e só um pedido que ainda está pendente.
    # Obs.: a confirmação real deveria vir do Stripe (webhook); ver "Limitações" no README.
    pedido = db.execute(
        "SELECT status FROM pedidos WHERE id = ? AND cliente_id = ?",
        (pedido_id, request.session.get("user_id")),
    ).fetchone()
    if not pedido:
        flash(request, "Pedido não encontrado", "error")
        return redirect_to(request, "cardapio")
    try:
        if pedido["status"] == "pendente":
            db.execute("UPDATE pedidos SET status = 'finalizado' WHERE id = ?", (pedido_id,))
            db.commit()
    except Exception:
        flash(request, "Erro ao confirmar pedido", "error")
        return redirect_to(request, "carrinho")

    request.session.pop("carrinho", None)
    request.session.pop("frete_calculado", None)
    request.session["ultimo_pedido"] = pedido_id
    flash(request, f"Pedido #{pedido_id} confirmado!", "success")
    return redirect_to(request, "pedido_finalizado", pedido_id=pedido_id)


@router.get("/pedido_finalizado")
def pedido_finalizado(request: Request, pedido_id: int | None = None):
    if not pedido_id:
        flash(request, "Pedido não encontrado", "error")
        return redirect_to(request, "cardapio")
    return render(request, "pedido_finalizado.html", pedido_id=pedido_id)
