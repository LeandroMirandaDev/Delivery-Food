"""Páginas públicas: cardápio, busca, quem somos, QR Code."""
import sqlite3
from io import BytesIO
from typing import Annotated

import qrcode
from fastapi import APIRouter, Depends, Request, Response

from ..config import INFO_PADRAO, settings
from ..database import get_db
from ..deps import admin_page
from ..services.pratos import pratos_por_categoria
from ..web import render

router = APIRouter(tags=["cardápio"])
DB = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("/")
def cardapio(request: Request, db: DB):
    info = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    return render(
        request,
        "menu.html",
        pratos=pratos_por_categoria(db),
        info=dict(info) if info else dict(INFO_PADRAO),
    )


@router.get("/buscar")
def buscar(request: Request, db: DB, q: str = ""):
    return render(request, "menu.html", pratos=pratos_por_categoria(db, q))


@router.get("/quem_somos")
def quem_somos(request: Request, db: DB):
    info = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    info = dict(info) if info else {
        "nome": "Nosso Restaurante",
        "descricao": "Informações em breve...",
        "endereco": "Endereço não cadastrado",
        "telefone": "",
        "email": "",
    }
    return render(request, "quem_somos.html", info=info, google_maps_api_key=settings.google_maps_api_key)


@router.get("/qrcode")
def qrcode_view(request: Request):
    img = qrcode.make(str(request.base_url))
    buffer = BytesIO()
    img.save(buffer, "PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")


@router.get("/mostrar_qrcode", dependencies=[Depends(admin_page)])
def mostrar_qrcode(request: Request):
    return render(request, "qrcode.html")


@router.get("/.well-known/appspecific/com.chrome.devtools.json", include_in_schema=False)
def chrome_devtools():
    return Response(status_code=204)
