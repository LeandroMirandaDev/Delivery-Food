"""Configurações da aplicação, lidas de variáveis de ambiente / arquivo .env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    secret_key: str = "troque-esta-chave-no-env"
    database_path: Path = BASE_DIR / "menu.db"
    upload_folder: Path = BASE_DIR / "static" / "imagens"

    admin_user: str = "admin"
    admin_password: str = "123"

    stripe_secret_key: str = ""
    stripe_public_key: str = "pk_test_..."
    google_maps_api_key: str = ""

    # Cria a Casa Roma de exemplo (dados fictícios) quando o banco está vazio
    dados_exemplo: bool = True

    # Liga as rotas de teste/debug (/debug/*, /testar_*). Deixe False em produção.
    debug: bool = False


settings = Settings()

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}
CATEGORIAS = ["prato_do_dia", "marmitas", "bebidas", "sobremesas"]

INFO_PADRAO = {
    "nome": "Restaurante Delícia",
    "descricao": "O melhor da culinária caseira",
    "endereco": "Endereço não cadastrado",
    "telefone": "",
    "email": "",
}
