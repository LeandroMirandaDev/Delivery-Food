"""
Senhas com PBKDF2-SHA256 (biblioteca padrão do Python, sem dependência extra).

Formato guardado no banco: pbkdf2_sha256$<iterações>$<sal>$<hash>
Bancos antigos tinham a senha em texto puro: o login ainda aceita esse formato
uma única vez e já regrava a senha protegida.
"""
import base64
import hashlib
import hmac
import secrets

ALGORITMO = "pbkdf2_sha256"
ITERACOES = 600_000


def _derivar(senha: str, sal: str, iteracoes: int) -> str:
    bruto = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal.encode(), iteracoes)
    return base64.b64encode(bruto).decode()


def gerar_hash(senha: str) -> str:
    sal = secrets.token_hex(16)
    return f"{ALGORITMO}${ITERACOES}${sal}${_derivar(senha, sal, ITERACOES)}"


def verificar(senha: str, guardada: str | None) -> tuple[bool, bool]:
    """Retorna (senha confere, precisa regravar com hash)."""
    if not senha or not guardada:
        return False, False
    if guardada.startswith(ALGORITMO + "$"):
        try:
            _, iteracoes, sal, esperado = guardada.split("$", 3)
            calculado = _derivar(senha, sal, int(iteracoes))
        except ValueError:
            return False, False
        return hmac.compare_digest(calculado, esperado), int(iteracoes) < ITERACOES
    # Formato antigo (texto puro)
    return hmac.compare_digest(senha, guardada), True
