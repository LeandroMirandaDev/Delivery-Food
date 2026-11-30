"""Distância, frete, geocodificação e CEP."""
import logging
from math import atan2, cos, radians, sin, sqrt

import requests

from ..config import settings

log = logging.getLogger(__name__)
HEADERS = {"User-Agent": "MeuRestauranteApp/1.0"}


def calcular_distancia(coord1: tuple[float, float], coord2: tuple[float, float]) -> float:
    """Distância em km entre (lat, lon) usando Haversine."""
    R = 6371
    lat1, lon1 = map(float, coord1)
    lat2, lon2 = map(float, coord2)
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))


def calcular_frete(distancia_km: float) -> float:
    """R$ 5 a cada 5 km iniciados (mínimo R$ 5)."""
    if distancia_km <= 0:
        return 0
    return max(5, (int(distancia_km // 5) + 1) * 5)


def obter_coordenadas_por_endereco(endereco: str) -> tuple[float | None, float | None]:
    if not endereco or not endereco.strip():
        return None, None

    if settings.google_maps_api_key:
        try:
            resp = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={
                    "address": endereco,
                    "key": settings.google_maps_api_key,
                    "region": "br",
                    "language": "pt-BR",
                },
                timeout=10,
            )
            data = resp.json() if resp.status_code == 200 else {}
            if data.get("status") == "OK" and data.get("results"):
                loc = data["results"][0]["geometry"]["location"]
                return loc["lat"], loc["lng"]
        except Exception as e:
            log.warning("Erro no Google Maps: %s", e)

    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"format": "json", "q": endereco},
            headers=HEADERS,
            timeout=10,
        )
        if resp.status_code == 200 and resp.json():
            primeiro = resp.json()[0]
            return float(primeiro["lat"]), float(primeiro["lon"])
    except Exception as e:
        log.warning("Erro no OpenStreetMap: %s", e)

    return None, None


def buscar_cep(cep: str) -> dict | None:
    """ViaCEP com fallback para BrasilAPI. Retorna None se não encontrar."""
    resp = requests.get(f"https://viacep.com.br/ws/{cep}/json/", timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        if "erro" not in data:
            lat, lng = obter_coordenadas_por_endereco(
                f"{data['logradouro']}, {data['localidade']}, {data['uf']}"
            )
            return {
                "logradouro": data["logradouro"],
                "bairro": data["bairro"],
                "cidade": data["localidade"],
                "estado": data["uf"],
                "cep": data["cep"],
                "latitude": lat,
                "longitude": lng,
            }

    resp = requests.get(f"https://brasilapi.com.br/api/cep/v2/{cep}", timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        lat, lng = obter_coordenadas_por_endereco(
            f"{data['street']}, {data['city']}, {data['state']}"
        )
        return {
            "logradouro": data["street"],
            "bairro": data["neighborhood"],
            "cidade": data["city"],
            "estado": data["state"],
            "cep": data["cep"],
            "latitude": lat,
            "longitude": lng,
        }
    return None
