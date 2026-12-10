from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from geopy.exc import GeocoderServiceError

from app.main import app
from app.services import geocoding


def _resp(json_body, status=200):
    req = httpx.Request("GET", geocoding._GEOAPIFY_GEOCODE_URL)
    return httpx.Response(status, json=json_body, request=req)


def test_geoapify_used_first_when_configured():
    with (
        patch("app.services.geocoding.settings.geoapify_api_key", "k"),
        patch("app.services.geocoding.httpx.get", return_value=_resp({"results": [{"lat": 18.5, "lon": 73.8}]})),
        patch.object(geocoding._geolocator, "geocode") as nom,
    ):
        assert geocoding.geocode("Pune") == (18.5, 73.8)
        nom.assert_not_called()


def test_geoapify_no_results_returns_none():
    with (
        patch("app.services.geocoding.settings.geoapify_api_key", "k"),
        patch("app.services.geocoding.httpx.get", return_value=_resp({"results": []})),
    ):
        assert geocoding.geocode("nowhere") is None


def test_falls_back_to_nominatim_when_geoapify_errors():
    loc = MagicMock(latitude=1.0, longitude=2.0)
    with (
        patch("app.services.geocoding.settings.geoapify_api_key", "k"),
        patch("app.services.geocoding.httpx.get", return_value=_resp({}, status=401)),
        patch.object(geocoding._geolocator, "geocode", return_value=loc),
    ):
        assert geocoding.geocode("Pune") == (1.0, 2.0)


def test_all_providers_failing_raises():
    with (
        patch("app.services.geocoding.settings.geoapify_api_key", ""),
        patch.object(geocoding._geolocator, "geocode", side_effect=GeocoderServiceError("629")),
    ):
        with pytest.raises(geocoding.GeocodingUnavailable):
            geocoding.geocode("Pune")


def test_api_returns_503_when_geocoding_unavailable():
    with patch(
        "app.routers.amenities.geocoding.geocode",
        side_effect=geocoding.GeocodingUnavailable("down"),
    ):
        r = TestClient(app).post(
            "/api/amenities/nearby",
            json={"location": "Pune", "amenity_type": "hospital", "radius_m": 1000},
        )
    assert r.status_code == 503
