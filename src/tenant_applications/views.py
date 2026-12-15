"""tenant_applications domain views.

4 ops. Views return service-assembled dicts; serializer_class = None
(controller exemption idiom, T4 ruling). Tenant-scoped: BearerAuthentication
+ IsAuthenticated (settings default) + verify_path_tenant (rails
TenantGuard family mirror, mismatch -> 403 FORBIDDEN).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, cast

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.guard import verify_path_tenant
from infra.pagination import page_params
from tenant_applications.service import TenantApplicationsService

if TYPE_CHECKING:
    # short-name idiom: long package name collides with short auth module
    # (mypy "Source file found twice")
    from auth import Principal

_service = TenantApplicationsService()


def _principal(request: Request) -> Principal:
    return cast("Principal", request.user)


def _body(request: Request) -> dict[str, object] | None:
    """Non-dict JSON body (list/str) becomes None; service raises 400 envelope."""
    data = request.data
    return data if isinstance(data, dict) else None


class TenantApplicationsView(APIView):
    """GET/POST /api/v1/tenants/{tenantId}/applications."""

    serializer_class = None

    def get(self, request: Request, tenant_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        page, page_size = page_params(request)
        return Response(_service.list_applications(tenant_id, page, page_size))

    def post(self, request: Request, tenant_id: uuid.UUID) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        return Response(_service.subscribe(tenant_id, _body(request)), status=201)


class TenantApplicationDetailView(APIView):
    """GET-free detail: PATCH/DELETE /api/v1/tenants/{tenantId}/applications/{clientId}."""

    serializer_class = None

    def patch(self, request: Request, tenant_id: uuid.UUID, client_id: str) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        return Response(_service.update(tenant_id, client_id, _body(request)))

    def delete(self, request: Request, tenant_id: uuid.UUID, client_id: str) -> Response:
        principal = _principal(request)
        verify_path_tenant(principal, tenant_id)
        _service.remove(tenant_id, client_id)
        return Response(status=204)
