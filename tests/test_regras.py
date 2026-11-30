from app.services.geo import calcular_distancia, calcular_frete
from app.services.senhas import gerar_hash, verificar
from app.web import data_br, formatar_moeda


def test_frete_e_cobrado_a_cada_5_km_iniciados():
    assert calcular_frete(0) == 0
    assert calcular_frete(0.4) == 5
    assert calcular_frete(4.99) == 5
    assert calcular_frete(5) == 10
    assert calcular_frete(12) == 15


def test_distancia_entre_dois_pontos_de_campinas():
    centro, barao_geraldo = (-22.9056, -47.0608), (-22.8178, -47.0742)
    assert 9 < calcular_distancia(centro, barao_geraldo) < 11


def test_valores_em_reais():
    assert formatar_moeda(3218.8) == "R$ 3.218,80"
    assert formatar_moeda(15) == "R$ 15,00"
    assert formatar_moeda(None) == "R$ 0,00"


def test_data_curta():
    assert data_br("2025-10-07 21:12:00") == "7 out 2025, 21h12"


def test_hash_de_senha():
    guardada = gerar_hash("minha-senha")
    assert verificar("minha-senha", guardada) == (True, False)
    assert verificar("outra", guardada)[0] is False


def test_swagger_mostra_so_a_api(cliente):
    caminhos = cliente.get("/openapi.json").json()["paths"]
    assert "/express/novo_pedido" in caminhos and "/saude" in caminhos
    assert "/carrinho" not in caminhos and "/admin" not in caminhos
