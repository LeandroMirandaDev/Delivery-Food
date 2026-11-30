"""Área administrativa: pratos, pedidos, relatório e informações do restaurante."""
import re
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel, field_validator

from ..config import CATEGORIAS, settings
from ..database import get_db
from ..deps import ApiError, admin_api, admin_page
from ..services.arquivos import allowed_file, secure_filename
from ..services.geo import obter_coordenadas_por_endereco
from ..web import flash, redirect_to, render, status_pedido

DB = Annotated[sqlite3.Connection, Depends(get_db)]

# Páginas HTML: sem login de admin -> redirect para /auth
router = APIRouter(tags=["admin"], dependencies=[Depends(admin_page)])
# Endpoints JSON: sem login de admin -> 401 {"error": "Não autorizado"}
api = APIRouter(tags=["admin"])


# ---------- pratos ----------
@router.get("/admin")
def admin(request: Request, db: DB, categoria: str = "prato_do_dia"):
    if categoria not in CATEGORIAS:
        categoria = "prato_do_dia"
    pratos = db.execute("SELECT * FROM pratos WHERE categoria = ? ORDER BY nome", (categoria,)).fetchall()
    contagem = dict(db.execute("SELECT categoria, COUNT(*) FROM pratos GROUP BY categoria").fetchall())
    return render(
        request,
        "admin.html",
        pratos=[dict(p) for p in pratos],
        categoria=categoria,
        contagem={c: contagem.get(c, 0) for c in CATEGORIAS},
    )


@router.post("/adicionar_prato")
def adicionar_prato(
    request: Request,
    db: DB,
    nome: Annotated[str, Form()],
    descricao: Annotated[str, Form()],
    preco: Annotated[float, Form()],
    categoria: Annotated[str, Form()],
    id: Annotated[str | None, Form()] = None,
    imagem: Annotated[UploadFile | None, File()] = None,
):
    nome_arquivo = None
    if imagem and imagem.filename and allowed_file(imagem.filename):
        nome_arquivo = secure_filename(imagem.filename)
        settings.upload_folder.mkdir(parents=True, exist_ok=True)
        (settings.upload_folder / nome_arquivo).write_bytes(imagem.file.read())

    try:
        if id:
            if nome_arquivo:
                db.execute(
                    "UPDATE pratos SET nome=?, descricao=?, preco=?, imagem=?, categoria=? WHERE id=?",
                    (nome, descricao, preco, nome_arquivo, categoria, id),
                )
            else:
                db.execute(
                    "UPDATE pratos SET nome=?, descricao=?, preco=?, categoria=? WHERE id=?",
                    (nome, descricao, preco, categoria, id),
                )
        else:
            db.execute(
                "INSERT INTO pratos (nome, descricao, preco, imagem, categoria) VALUES (?, ?, ?, ?, ?)",
                (nome, descricao, preco, nome_arquivo, categoria),
            )
        db.commit()
        flash(request, "Prato salvo com sucesso!", "success")
    except Exception:
        db.rollback()
        flash(request, "Erro ao salvar prato", "error")

    return redirect_to(request, "admin", categoria=categoria)


@router.get("/excluir_prato/{id}")
def excluir_prato(request: Request, db: DB, id: int):
    prato = db.execute("SELECT * FROM pratos WHERE id = ?", (id,)).fetchone()
    if not prato:
        flash(request, "Prato não encontrado", "error")
        return redirect_to(request, "admin")
    try:
        db.execute("DELETE FROM pratos WHERE id = ?", (id,))
        db.commit()
        flash(request, "Prato excluído com sucesso", "success")
    except Exception:
        flash(request, "Erro ao excluir prato", "error")
    return redirect_to(request, "admin", categoria=prato["categoria"])


# ---------- pedidos ----------
@router.get("/admin/pedidos")
def admin_pedidos(request: Request, db: DB):
    pedidos = db.execute(
        """SELECT p.*, u.nome AS cliente_nome
           FROM pedidos p LEFT JOIN usuarios u ON p.cliente_id = u.id
           ORDER BY p.data DESC"""
    ).fetchall()
    return render(request, "admin_pedidos.html", pedidos=[dict(p) for p in pedidos])


STATUS_VALIDOS = ["pendente", "finalizado", "preparando", "pronto", "saiu_entrega", "entregue", "cancelado"]


@router.post("/atualizar_status/{pedido_id}")
def atualizar_status(request: Request, db: DB, pedido_id: int, status: Annotated[str, Form()] = ""):
    if status not in STATUS_VALIDOS:
        flash(request, "Status inválido", "error")
        return redirect_to(request, "admin_pedidos")
    db.execute("UPDATE pedidos SET status = ? WHERE id = ?", (status, pedido_id))
    db.commit()
    flash(request, f"Pedido nº {pedido_id}: {status_pedido(status).lower()}.", "success")
    return redirect_to(request, "admin_pedidos")


# ---------- relatório ----------
def _ultimos_7_dias(linhas) -> list[tuple[str, float]]:
    """Completa com zero os dias sem venda, para o gráfico sempre mostrar a semana inteira."""
    from datetime import date, timedelta

    por_dia = {str(l["dia"]): float(l["faturamento"] or 0) for l in linhas}
    hoje = date.today()
    dias = [(hoje - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    return [(d, por_dia.get(d, 0.0)) for d in dias]

@router.get("/relatorio")
def relatorio(request: Request, db: DB):
    um = lambda sql, *p: db.execute(sql, p).fetchone()[0] or 0  # noqa: E731

    total_pedidos = um("SELECT COUNT(*) FROM pedidos WHERE status != 'cancelado'")
    faturamento_total = um("SELECT SUM(total) FROM pedidos WHERE status != 'cancelado'")
    pedidos_cancelados = um("SELECT COUNT(*) FROM pedidos WHERE status = 'cancelado'")

    categorias_labels = ["Prato do Dia", "Bebidas", "Marmitas", "Sobremesas"]
    vendas_categorias, quantidade_categorias = [], []
    for categoria in ["prato_do_dia", "bebidas", "marmitas", "sobremesas"]:
        base = """FROM itens_pedido ip
                  JOIN pratos p ON ip.prato_id = p.id
                  JOIN pedidos ped ON ip.pedido_id = ped.id
                  WHERE p.categoria = ? AND ped.status != 'cancelado'"""
        vendas_categorias.append(float(um(f"SELECT SUM(ip.preco_unitario * ip.quantidade) {base}", categoria)))
        quantidade_categorias.append(um(f"SELECT COUNT(DISTINCT ip.pedido_id) {base}", categoria))

    metodos = db.execute(
        """SELECT metodo_pagamento, COUNT(*) AS quantidade, SUM(total) AS valor_total
           FROM pedidos WHERE metodo_pagamento IS NOT NULL AND status != 'cancelado'
           GROUP BY metodo_pagamento"""
    ).fetchall()

    evolucao = db.execute(
        """SELECT DATE(data) AS dia, SUM(total) AS faturamento
           FROM pedidos WHERE data >= date('now', '-7 days') AND status != 'cancelado'
           GROUP BY DATE(data) ORDER BY dia"""
    ).fetchall()

    pedidos_recentes = db.execute(
        """SELECT p.*, u.nome AS cliente_nome
           FROM pedidos p LEFT JOIN usuarios u ON p.cliente_id = u.id
           ORDER BY p.data DESC LIMIT 10"""
    ).fetchall()

    top_clientes = db.execute(
        """SELECT u.nome, COUNT(p.id) AS total_pedidos, SUM(p.total) AS total_gasto
           FROM pedidos p JOIN usuarios u ON p.cliente_id = u.id
           WHERE p.status != 'cancelado'
           GROUP BY u.id, u.nome ORDER BY total_gasto DESC LIMIT 5"""
    ).fetchall()

    return render(
        request,
        "relatorio.html",
        total_pedidos=total_pedidos,
        faturamento_total=faturamento_total,
        pedidos_cancelados=pedidos_cancelados,
        categorias_labels=categorias_labels,
        vendas_categorias=vendas_categorias,
        quantidade_categorias=quantidade_categorias,
        metodos_labels=[m["metodo_pagamento"] for m in metodos],
        metodos_data=[m["quantidade"] for m in metodos],
        evolucao_labels=[d for d, _ in _ultimos_7_dias(evolucao)],
        evolucao_data=[v for _, v in _ultimos_7_dias(evolucao)],
        pedidos_recentes=[dict(p) for p in pedidos_recentes],
        top_clientes=[dict(c) for c in top_clientes],
    )


# ---------- informações do restaurante ----------
@router.get("/admin/info")
def admin_info(request: Request, db: DB):
    info = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    return render(request, "admin_info.html", info=dict(info) if info else None,
                  google_maps_api_key=settings.google_maps_api_key)


@router.post("/configurar_restaurante_coordenadas")
def configurar_restaurante_coordenadas(
    request: Request,
    db: DB,
    lat: Annotated[float, Form()],
    lon: Annotated[float, Form()],
    endereco: Annotated[str, Form()] = "",
):
    existente = db.execute("SELECT id FROM restaurante_info LIMIT 1").fetchone()
    if existente:
        db.execute(
            "UPDATE restaurante_info SET latitude = ?, longitude = ?, endereco = ? WHERE id = ?",
            (lat, lon, endereco, existente["id"]),
        )
    else:
        db.execute(
            "INSERT INTO restaurante_info (nome, descricao, endereco, latitude, longitude) VALUES (?, ?, ?, ?, ?)",
            ("Restaurante Delícia", "O melhor da culinária caseira", endereco, lat, lon),
        )
    db.commit()
    flash(request, "Coordenadas do restaurante configuradas!", "success")
    return redirect_to(request, "admin_info")


@api.get("/api/quem_somos")
def quem_somos_get(db: DB):
    info = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    return dict(info) if info else {"message": "No data found"}


class RestauranteInfoIn(BaseModel):
    nome: str
    descricao: str
    endereco: str
    telefone: str = ""
    email: str = ""
    latitude: float | None = None
    longitude: float | None = None
    # identidade visual
    cor_marca: str | None = None
    instagram: str | None = None
    facebook: str | None = None
    youtube: str | None = None

    @field_validator("latitude", "longitude", "cor_marca", "instagram", "facebook", "youtube", mode="before")
    @classmethod
    def _vazio_vira_none(cls, v):
        # o formulário manda "" quando o campo está vazio
        return None if v == "" else v

    @field_validator("cor_marca")
    @classmethod
    def _cor_hex(cls, v):
        if v is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("Use uma cor no formato #RRGGBB")
        return v


@api.post("/api/quem_somos", dependencies=[Depends(admin_api)])
def quem_somos_post(db: DB, dados: RestauranteInfoIn):
    # Recalcula as coordenadas sempre que o endereço é salvo
    lat, lon = obter_coordenadas_por_endereco(dados.endereco)
    lat = lat or dados.latitude
    lon = lon or dados.longitude

    campos = {
        "nome": dados.nome, "descricao": dados.descricao, "endereco": dados.endereco,
        "telefone": dados.telefone, "email": dados.email, "latitude": lat, "longitude": lon,
        "cor_marca": dados.cor_marca, "instagram": dados.instagram,
        "facebook": dados.facebook, "youtube": dados.youtube,
    }
    try:
        existente = db.execute("SELECT id FROM restaurante_info LIMIT 1").fetchone()
        if existente:
            sets = ", ".join(f"{c} = ?" for c in campos)
            db.execute(
                f"UPDATE restaurante_info SET {sets}, data_atualizacao = CURRENT_TIMESTAMP WHERE id = ?",
                (*campos.values(), existente["id"]),
            )
        else:
            cols = ", ".join(campos)
            marks = ", ".join("?" for _ in campos)
            db.execute(f"INSERT INTO restaurante_info ({cols}) VALUES ({marks})", tuple(campos.values()))
        db.commit()
    except Exception as e:
        db.rollback()
        raise ApiError(str(e), 500)

    return {
        "success": True,
        "coordenadas_calculadas": {"latitude": lat, "longitude": lon, "endereco": dados.endereco},
    }


LOGO_EXTENSOES = {"png", "jpg", "jpeg", "svg", "webp"}


@router.post("/admin/logo")
def enviar_logo(request: Request, db: DB, logo: Annotated[UploadFile, File()]):
    extensao = (logo.filename or "").rsplit(".", 1)[-1].lower()
    if extensao not in LOGO_EXTENSOES:
        flash(request, "Envie o logo em PNG, JPG, SVG ou WEBP.", "danger")
        return redirect_to(request, "admin_info")

    pasta = settings.upload_folder.parent / "marca"
    pasta.mkdir(parents=True, exist_ok=True)
    nome_arquivo = f"logo.{extensao}"
    for antigo in pasta.glob("logo.*"):
        antigo.unlink()
    (pasta / nome_arquivo).write_bytes(logo.file.read())

    existente = db.execute("SELECT id FROM restaurante_info LIMIT 1").fetchone()
    if not existente:
        flash(request, "Salve as informações do restaurante antes de enviar o logo.", "danger")
        return redirect_to(request, "admin_info")
    db.execute("UPDATE restaurante_info SET logo = ? WHERE id = ?", (f"marca/{nome_arquivo}", existente["id"]))
    db.commit()
    flash(request, "Logo atualizado.", "success")
    return redirect_to(request, "admin_info")


@router.post("/admin/logo/remover")
def remover_logo(request: Request, db: DB):
    db.execute("UPDATE restaurante_info SET logo = NULL")
    db.commit()
    flash(request, "Logo removido. O site volta a mostrar a inicial do nome.", "success")
    return redirect_to(request, "admin_info")


@api.get("/verificar_coordenadas")
def verificar_coordenadas(db: DB):
    r = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    if not r:
        return {"error": "Restaurante não configurado"}
    return {k: r[k] for k in ("endereco", "latitude", "longitude", "data_atualizacao")}
