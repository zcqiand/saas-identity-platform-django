"""client_menus domain views.

7 ops. Views return service-assembled dicts; serializer_class = None
(controller exemption idiom, T4 ruling). JWT required (settings default),
no tenant guard (oracle mirror).
"""

from __future__ import annotations

import uuid

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from client_menus.service import ClientMenusService

_service = ClientMenusService()


def _body(request: Request) -> dict[str, object] | None:
    data = request.data
    return data if isinstance(data, dict) else None


class ClientMenusView(APIView):
    """GET/POST /api/v1/clients/{clientId}/menus."""

    serializer_class = None

    def get(self, _request: Request, client_id: str) -> Response:
        return Response(_service.list_menus(client_id))

    def post(self, request: Request, client_id: str) -> Response:
        return Response(_service.create_menu(client_id, _body(request)))


class ClientMenuDetailView(APIView):
    """GET/PATCH/DELETE /api/v1/clients/{clientId}/menus/{menuId}."""

    serializer_class = None

    # Django URL kwargs are name-bound to the route converter, so the unused
    # client_id cannot be renamed; ARG002 waived with reason (T7).
    def get(
        self,
        _request: Request,
        client_id: str,  # noqa: ARG002 -- URL kwarg name-bound, menu addressed by menuId
        menu_id: uuid.UUID,
    ) -> Response:
        return Response(_service.get_menu(menu_id))

    def patch(
        self,
        request: Request,
        client_id: str,  # noqa: ARG002 -- URL kwarg name-bound, menu addressed by menuId
        menu_id: uuid.UUID,
    ) -> Response:
        return Response(_service.update_menu(menu_id, _body(request)))

    def delete(
        self,
        _request: Request,
        client_id: str,  # noqa: ARG002 -- URL kwarg name-bound, menu addressed by menuId
        menu_id: uuid.UUID,
    ) -> Response:
        _service.delete_menu(menu_id)
        return Response(status=204)


class ClientMenuParentView(APIView):
    """PATCH /api/v1/clients/{clientId}/menus/{menuId}/parent."""

    serializer_class = None

    def patch(
        self,
        request: Request,
        client_id: str,  # noqa: ARG002 -- URL kwarg name-bound, menu addressed by menuId
        menu_id: uuid.UUID,
    ) -> Response:
        return Response(_service.move_menu(menu_id, _body(request)))


class ClientMenuReorderView(APIView):
    """PUT /api/v1/clients/{clientId}/menus/{menuId}/reorder."""

    serializer_class = None

    def put(self, request: Request, client_id: str, menu_id: uuid.UUID) -> Response:
        return Response(_service.reorder_menus(client_id, menu_id, _body(request)))
