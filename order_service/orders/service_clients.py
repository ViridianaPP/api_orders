from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests
from django.conf import settings
from rest_framework.exceptions import APIException


@dataclass(frozen=True)
class ExternalServiceResponse:
    status_code: int
    json: dict[str, Any] | None


class ExternalServiceUnavailable(APIException):
    status_code = 503
    default_detail = 'No se pudo contactar al servicio externo.'
    default_code = 'external_service_unavailable'


class ExternalServiceBadResponse(APIException):
    status_code = 502
    default_detail = 'El servicio externo respondió de forma inválida.'
    default_code = 'external_service_bad_response'


def _request(
    method: str,
    url: str,
    *,
    json: dict[str, Any] | None = None,
    auth_token: str | None = None,
    timeout: int = 5,
) -> ExternalServiceResponse:
    headers = {}
    if auth_token:
        headers['Authorization'] = f'Bearer {auth_token}'
    try:
        response = requests.request(method, url, json=json, headers=headers, timeout=timeout)
        data = None
        if response.content:
            try:
                data = response.json()
            except ValueError:
                data = None
        return ExternalServiceResponse(status_code=response.status_code, json=data)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
        raise ExternalServiceUnavailable() from exc
    except requests.exceptions.RequestException as exc:
        raise ExternalServiceBadResponse() from exc


def fetch_user_profile(user_id: int) -> dict[str, Any] | None:
    """Identity Service es AllowAny, no requiere token."""
    url = f"{settings.IDENTITY_SERVICE_URL}/api/users/{user_id}/profile/"
    res = _request('GET', url)

    if res.status_code == 404:
        return None
    if 200 <= res.status_code < 300 and isinstance(res.json, dict):
        return res.json

    raise ExternalServiceBadResponse(detail={
        'error': 'Respuesta inválida desde Identity Service',
        'status_code': res.status_code,
    })


def fetch_product(product_id: int, auth_token: str | None = None) -> dict[str, Any] | None:
    """Product Service requiere JWT — se reenvía el token del usuario."""
    url = f"{settings.PRODUCT_SERVICE_URL}/api/products/{product_id}/"
    res = _request('GET', url, auth_token=auth_token)

    if res.status_code == 404:
        return None
    if 200 <= res.status_code < 300 and isinstance(res.json, dict):
        return res.json

    raise ExternalServiceBadResponse(detail={
        'error': 'Respuesta inválida desde Product Service',
        'status_code': res.status_code,
    })


def reduce_stock(items: list[dict[str, int]], auth_token: str | None = None) -> None:
    """Reduce stock en Product Service.

    Formato esperado por Product Service (según implementación del equipo 2):
        [
          {"id": 1, "cantidad": 2},
          ...
        ]
    """

    url = f"{settings.PRODUCT_SERVICE_URL}/api/products/reduce-stock/"
    res = _request('POST', url, json=items, auth_token=auth_token)

    if 200 <= res.status_code < 300:
        return

    raise ExternalServiceBadResponse(detail={
        'error': 'No se pudo reducir el stock en Product Service',
        'status_code': res.status_code,
        'response': res.json,
    })
