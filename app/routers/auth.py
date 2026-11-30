"""Login, cadastro, logout e perfil."""
import hmac
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request

from ..config import settings
from ..database import get_db
from ..deps import ApiError, cliente_api, cliente_page
from ..services.senhas import gerar_hash, verificar
from ..web import flash, redirect_to, render

router = APIRouter(tags=["autenticação"])
DB = Annotated[sqlite3.Connection, Depends(get_db)]
OptForm = Annotated[str | None, Form()]


@router.get("/auth")
def auth(request: Request):
    return render(request, "auth.html")


@router.post("/auth")
def auth_post(
    request: Request,
    db: DB,
    # A mesma página tem dois formulários: login (usuario/senha) e cadastro (nome/email/senha/...)
    usuario: OptForm = None,
    senha: OptForm = None,
    nome: OptForm = None,
    email: OptForm = None,
    cep: OptForm = "",
    rua: OptForm = "",
    numero: OptForm = "",
    complemento: OptForm = "",
    bairro: OptForm = "",
    cidade: OptForm = "",
    estado: OptForm = "",
):
    session = request.session

    if usuario is not None:  # ----- login
        if hmac.compare_digest(usuario, settings.admin_user) and hmac.compare_digest(senha or "", settings.admin_password):
            session["admin"] = True
            flash(request, "Login de administrador bem-sucedido!", "success")
            return redirect_to(request, "admin")

        user = db.execute("SELECT * FROM usuarios WHERE email = ?", (usuario,)).fetchone()
        confere, regravar = verificar(senha or "", user["senha"] if user else None)
        if not user or not confere:
            # Mesma mensagem nos dois casos: não revela quais e-mails têm conta
            flash(request, "E-mail ou senha incorretos.", "danger")
        else:
            if regravar:
                db.execute("UPDATE usuarios SET senha = ? WHERE id = ?", (gerar_hash(senha), user["id"]))
                db.commit()
            session["usuario"] = user["nome"]
            session["user_id"] = user["id"]
            session["cliente_logado"] = True
            flash(request, "Login bem-sucedido!", "success")
            return redirect_to(request, "cardapio")

    elif nome is not None:  # ----- cadastro
        try:
            if db.execute("SELECT 1 FROM usuarios WHERE email = ?", (email,)).fetchone():
                flash(request, "Este e-mail já está cadastrado.", "danger")
            else:
                db.execute(
                    """INSERT INTO usuarios
                       (nome, email, senha, cep, rua, numero, complemento, bairro, cidade, estado)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (nome, email, gerar_hash(senha or ""), cep, rua, numero, complemento, bairro, cidade, estado),
                )
                db.commit()
                flash(request, "Cadastro realizado com sucesso! Faça login.", "success")
                return redirect_to(request, "auth")
        except Exception as e:
            db.rollback()
            flash(request, f"Erro ao cadastrar usuário: {e}", "danger")

    # Em caso de erro, volta para a mesma aba com o que a pessoa já digitou (menos a senha)
    valores = {"usuario": usuario or "", "nome": nome or "", "email": email or "", "cep": cep or "",
               "rua": rua or "", "numero": numero or "", "complemento": complemento or "",
               "bairro": bairro or "", "cidade": cidade or "", "estado": estado or ""}
    return render(request, "auth.html", modo="cadastro" if nome is not None else "login", valores=valores)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    flash(request, "Você saiu da sessão.", "info")
    return redirect_to(request, "cardapio")


@router.get("/api/usuario")
def api_usuario(db: DB, user_id: Annotated[int, Depends(cliente_api)]):
    usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,)).fetchone()
    if not usuario:
        raise ApiError("Usuário não encontrado", 404)
    return dict(usuario)


@router.get("/perfil")
def perfil(request: Request, db: DB, user_id: Annotated[int, Depends(cliente_page)]):
    usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,)).fetchone()
    if usuario:
        request.session["usuario_email"] = usuario["email"]
    # Obs.: o template perfil.html não existe no projeto original (o perfil é editado pelo modal do menu_base).
    return render(request, "perfil.html", usuario=dict(usuario) if usuario else None)


@router.post("/atualizar_perfil")
def atualizar_perfil(
    request: Request,
    db: DB,
    user_id: Annotated[int, Depends(cliente_page)],
    nome: OptForm = None,
    email: OptForm = None,
    cep: OptForm = None,
    rua: OptForm = None,
    numero: OptForm = None,
    complemento: OptForm = None,
    bairro: OptForm = None,
    cidade: OptForm = None,
    estado: OptForm = None,
):
    try:
        db.execute(
            """UPDATE usuarios
               SET nome = ?, email = ?, cep = ?, rua = ?, numero = ?,
                   complemento = ?, bairro = ?, cidade = ?, estado = ?
               WHERE id = ?""",
            (nome, email, cep, rua, numero, complemento, bairro, cidade, estado, user_id),
        )
        db.commit()
        request.session["usuario"] = nome
        request.session["usuario_email"] = email
        flash(request, "Perfil atualizado com sucesso!", "success")
        return redirect_to(request, "cardapio", saved="true")
    except Exception as e:
        flash(request, f"Erro ao atualizar perfil: {e}", "error")
        return redirect_to(request, "cardapio")
