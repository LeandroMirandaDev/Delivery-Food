"""
Rotas de teste/diagnóstico de geolocalização e frete.
Só são registradas quando DEBUG=true no .env.
"""
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from ..database import get_db, migrate_database
from ..services.geo import calcular_distancia, calcular_frete
from ..web import flash, redirect_to

router = APIRouter(tags=["debug"], include_in_schema=True)
DB = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("/migrate-db")
def migrate_db_route(request: Request):
    migrate_database()
    flash(request, "Migração do banco de dados concluída!", "success")
    return redirect_to(request, "cardapio")


@router.get("/debug/user-data")
def debug_user_data(request: Request, db: DB):
    user_id = request.session.get("user_id")
    if not user_id:
        return {"error": "Usuário não logado"}
    usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (user_id,)).fetchone()
    return dict(usuario) if usuario else {"error": "Usuário não encontrado"}


@router.get("/debug/coordenadas")
def debug_coordenadas(request: Request, db: DB):
    r = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    lat, lon = request.session.get("cliente_lat"), request.session.get("cliente_lon")
    resultado = {
        "restaurante": {
            "nome": r["nome"] if r else "Não configurado",
            "endereco": r["endereco"] if r else "Não configurado",
            "latitude": r["latitude"] if r else None,
            "longitude": r["longitude"] if r else None,
            "status": "CONFIGURADO" if r and r["latitude"] else "NÃO CONFIGURADO",
        },
        "cliente": {"latitude": lat, "longitude": lon, "status": "DEFINIDA" if lat else "NÃO DEFINIDA"},
    }
    if r and r["latitude"] and lat:
        d = calcular_distancia((r["latitude"], r["longitude"]), (lat, lon))
        resultado["distancia_calculada"] = round(d, 2)
        resultado["frete_calculado"] = calcular_frete(d)
    return resultado


@router.get("/testar_geolocalizacao", response_class=HTMLResponse)
def testar_geolocalizacao():
    return """
    <html><body style="font-family: Arial, sans-serif; padding: 20px;">
      <h3>🔍 Teste de Geolocalização</h3>
      <button onclick="testarGeo()" style="padding: 10px 20px;">📍 Testar Minha Localização</button>
      <div id="resultado" style="margin-top: 20px;"></div>
      <script>
      function testarGeo() {
        const out = document.getElementById('resultado');
        if (!navigator.geolocation) { out.textContent = '❌ Geolocalização não suportada'; return; }
        out.textContent = '🔄 Obtendo localização...';
        navigator.geolocation.getCurrentPosition(
          p => {
            const {latitude: lat, longitude: lon, accuracy: acc} = p.coords;
            out.innerHTML = `✅ Lat: ${lat}<br>Lon: ${lon}<br>Precisão: ${acc} m<br><br>
              <a href="/definir_localizacao_test?lat=${lat}&lon=${lon}">💾 Usar estas coordenadas</a>`;
          },
          e => { out.textContent = '❌ Erro na geolocalização (código ' + e.code + ')'; },
          { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
        );
      }
      </script>
    </body></html>
    """


@router.get("/definir_localizacao_test")
def definir_localizacao_test(request: Request, db: DB, lat: float | None = None, lon: float | None = None):
    if lat is None or lon is None:
        flash(request, "❌ Erro ao definir localização", "error")
        return redirect_to(request, "carrinho")
    request.session.update(cliente_lat=lat, cliente_lon=lon, location_accuracy=10)
    if "user_id" in request.session:
        db.execute("UPDATE usuarios SET latitude = ?, longitude = ? WHERE id = ?",
                   (lat, lon, request.session["user_id"]))
        db.commit()
    flash(request, "✅ Localização definida com sucesso via teste!", "success")
    return redirect_to(request, "carrinho")


@router.get("/testar_distancia", response_class=HTMLResponse)
def testar_distancia(db: DB, lat: float = -23.5505, lon: float = -46.6333):
    r = db.execute("SELECT * FROM restaurante_info LIMIT 1").fetchone()
    if not r or not r["latitude"]:
        return "❌ Restaurante não configurado!"
    d = calcular_distancia((r["latitude"], r["longitude"]), (lat, lon))
    return f"""
    <html><body style="font-family: Arial, sans-serif; padding: 20px;">
      <h3>🧮 Teste de Distância e Frete</h3>
      <p><b>Origem:</b> {r['nome']} — {r['endereco']} ({r['latitude']}, {r['longitude']})</p>
      <p><b>Destino:</b> {lat}, {lon}</p>
      <p>🚗 <b>Distância:</b> {d:.2f} km<br>💰 <b>Frete:</b> R$ {calcular_frete(d):.2f}</p>
      <a href="/testar_geolocalizacao">📍 Testar minha localização real</a>
    </body></html>
    """
