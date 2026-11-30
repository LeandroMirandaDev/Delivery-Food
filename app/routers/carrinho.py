"""Carrinho (guardado na sessão), localização, frete e CEP."""
import logging
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..config import settings
from ..database import get_db
from ..deps import ApiError
from ..services import geo
from ..services.pratos import obter_prato_por_id
from ..web import flash, redirect_to, render

router = APIRouter(tags=["carrinho"])
log = logging.getLogger(__name__)
DB = Annotated[sqlite3.Connection, Depends(get_db)]


def _coordenadas_restaurante(db: sqlite3.Connection):
    r = db.execute("SELECT latitude, longitude FROM restaurante_info LIMIT 1").fetchone()
    if r and r["latitude"] is not None and r["longitude"] is not None:
        return r["latitude"], r["longitude"]
    return None


@router.post("/adicionar_ao_carrinho")
def adicionar_ao_carrinho(
    request: Request,
    db: DB,
    prato_id: Annotated[int, Form()],
    quantidade: Annotated[int, Form()] = 1,
):
    if not request.session.get("cliente_logado"):
        flash(request, "Você precisa estar logado para fazer pedidos.")
        return redirect_to(request, "auth")

    prato = obter_prato_por_id(db, prato_id)
    if not prato:
        flash(request, "Prato não encontrado.", "error")
        return redirect_to(request, "cardapio")

    carrinho = request.session.get("carrinho", {})
    chave = str(prato_id)
    if chave in carrinho:
        carrinho[chave]["quantidade"] += quantidade
    else:
        carrinho[chave] = {
            "nome": prato["nome"],
            "preco": prato["preco"],
            "imagem": prato["imagem"],
            "quantidade": quantidade,
        }
    request.session["carrinho"] = carrinho
    flash(request, f'{prato["nome"]} adicionado ao carrinho!', "success")
    return redirect_to(request, "carrinho")


def _calcular_frete_usuario(request: Request, db: sqlite3.Connection) -> tuple[float, bool]:
    """Calcula o frete a partir do endereço salvo do cliente. Retorna (frete, tem_endereco)."""
    session = request.session
    if not (session.get("cliente_logado") and session.get("user_id")):
        return 0, False

    usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (session["user_id"],)).fetchone()
    if not (usuario and usuario["cep"] and usuario["rua"] and usuario["numero"]):
        return 0, False

    try:
        lat, lng = usuario["latitude"], usuario["longitude"]
        if not (lat and lng):
            endereco = f"{usuario['rua']}, {usuario['numero']}, {usuario['bairro']}, {usuario['cidade']}"
            lat, lng = geo.obter_coordenadas_por_endereco(endereco)
            if not (lat and lng):
                return 0, True
            db.execute("UPDATE usuarios SET latitude = ?, longitude = ? WHERE id = ?", (lat, lng, session["user_id"]))
            db.commit()

        restaurante = _coordenadas_restaurante(db)
        if not restaurante:
            return 0, True

        frete = geo.calcular_frete(geo.calcular_distancia(restaurante, (lat, lng)))
        session["frete_calculado"] = frete
        session["cliente_lat"], session["cliente_lon"] = lat, lng
        return frete, True
    except Exception as e:
        log.warning("Erro ao calcular frete: %s", e)
        return 0, True


@router.get("/carrinho")
def carrinho(request: Request, db: DB):
    session = request.session
    if "ultimo_pedido" in session:
        pedido_id = session.pop("ultimo_pedido")
        return redirect_to(request, "pedido_finalizado", pedido_id=pedido_id)

    itens = session.get("carrinho", {})
    if not itens:
        return render(request, "carrinho_vazio.html")
    total = sum(float(i["preco"]) * int(i["quantidade"]) for i in itens.values())

    frete, tem_endereco = _calcular_frete_usuario(request, db)
    if not tem_endereco:
        frete = session.get("frete_calculado", 0)

    return render(
        request,
        "carrinho.html",
        carrinho=itens,
        total=total,
        frete=frete,
        tem_endereco=tem_endereco,
        total_final=total + frete,
        stripe_public_key=settings.stripe_public_key,
    )


@router.post("/remover_item/{prato_id}")
def remover_item(request: Request, prato_id: int):
    carrinho = request.session.get("carrinho", {})
    if carrinho.pop(str(prato_id), None) is not None:
        request.session["carrinho"] = carrinho
        flash(request, "Prato removido do carrinho.", "success")
    else:
        flash(request, "Prato não encontrado no carrinho.", "error")
    return redirect_to(request, "carrinho")


class LocalizacaoIn(BaseModel):
    lat: float | None = None
    lon: float | None = None
    accuracy: float | None = None


@router.post("/salvar_localizacao")
def salvar_localizacao(request: Request, db: DB, dados: LocalizacaoIn):
    if dados.lat is None or dados.lon is None:
        raise ApiError("Dados inválidos", 400)

    request.session["cliente_lat"] = dados.lat
    request.session["cliente_lon"] = dados.lon
    request.session["location_accuracy"] = dados.accuracy

    if "user_id" in request.session:
        db.execute(
            "UPDATE usuarios SET latitude = ?, longitude = ? WHERE id = ?",
            (dados.lat, dados.lon, request.session["user_id"]),
        )
        db.commit()
    return {"success": True}


@router.get("/calcular_frete")
def calcular_frete_rota(request: Request, db: DB, lat: float, lon: float):
    try:
        # Sem coordenadas do restaurante, usa o centro de SP como no código original
        restaurante = _coordenadas_restaurante(db) or (-23.5505, -46.6333)
        distancia = geo.calcular_distancia(restaurante, (lat, lon))
        frete = geo.calcular_frete(distancia)
        request.session["frete_calculado"] = frete
        return {"distancia": round(distancia, 1), "frete": frete}
    except Exception as e:
        log.error("Erro ao calcular frete: %s", e)
        return JSONResponse({"error": "Erro ao calcular frete", "distancia": 0, "frete": 0}, status_code=500)


@router.get("/buscar_cep/{cep}")
def buscar_cep(cep: str):
    cep = "".join(filter(str.isdigit, cep))
    if len(cep) != 8:
        return JSONResponse({"erro": "CEP inválido"}, status_code=400)
    try:
        dados = geo.buscar_cep(cep)
    except Exception as e:
        return JSONResponse({"erro": f"Erro ao buscar CEP: {e}"}, status_code=500)
    if dados is None:
        return JSONResponse({"erro": "CEP não encontrado"}, status_code=404)
    return dados
