"""Forward geocoding: place name -> (lat, lon).

Provider order: Geoapify (if GEOAPIFY_API_KEY is set) -> Nominatim.
The public Nominatim server rate-limits and often blocks shared cloud IPs
(e.g. Render, Heroku), so it is only a fallback.
"""
from __future__ import annotations

import logging
from typing import Optional, Tuple

import httpx
from geopy.exc import GeopyError
from geopy.geocoders import Nominatim

from app.config import settings

logger = logging.getLogger(__name__)

_GEOAPIFY_GEOCODE_URL = "https://api.geoapify.com/v1/geocode/search"
_TIMEOUT_S = 10.0

_geolocator = Nominatim(user_agent=settings.nominatim_user_agent, timeout=_TIMEOUT_S)


class GeocodingUnavailable(Exception):
    """Every geocoding provider failed (as opposed to "location not found")."""


def _geoapify(location_name: str) -> Optional[Tuple[float, float]]:
    params = {
        "text": location_name,
        "format": "json",
        "limit": 1,
        "apiKey": settings.geoapify_api_key,
    }
    resp = httpx.get(_GEOAPIFY_GEOCODE_URL, params=params, timeout=_TIMEOUT_S)
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        return None
    return float(results[0]["lat"]), float(results[0]["lon"])


def _nominatim(location_name: str) -> Optional[Tuple[float, float]]:
    result = _geolocator.geocode(location_name)
    if result is None:
        return None
    return result.latitude, result.longitude


def geocode(location_name: str) -> Optional[Tuple[float, float]]:
    """Return (lat, lon), or None if no provider recognises the place.

    Raises GeocodingUnavailable if every provider errored.
    """
    providers = []
    if settings.geoapify_api_key:
        providers.append(("geoapify", _geoapify))
    providers.append(("nominatim", _nominatim))

    errors: list[str] = []
    for name, provider in providers:
        try:
            return provider(location_name)
        except (httpx.HTTPError, GeopyError, KeyError, ValueError) as e:
            logger.warning("geocoding via %s failed for %r: %s", name, location_name, e)
            errors.append(f"{name}: {e}")

    raise GeocodingUnavailable("; ".join(errors))
