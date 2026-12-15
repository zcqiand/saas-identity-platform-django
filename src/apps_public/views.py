"""apps_public domain views.

1 op (M04.F01.I06). Anonymous-reachable public face: no authentication, no
permission gate (tree note "public endpoint anonymous readable"; nextjs
oracle route has no auth call). Response = OAuthClientPublicInfo 3 keys
exactly {clientId, clientName, status} (oracle canonical; status smallint
passthrough). Disabled (status != 1) client -> 404 (oracle where status=1).
"""

from __future__ import annotations

from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.errors import NotFoundError


class ClientPublicView(APIView):
    """GET /api/v1/clients/{clientId}."""

    serializer_class = None
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request, client_id: str) -> Response:
        from entities import models as entities

        row = entities.OauthClient.objects.filter(client_id=client_id, status=1).first()
        if row is None:
            raise NotFoundError(f"App {client_id} not found")
        return Response(
            {
                "clientId": row.client_id,
                "clientName": row.client_name,
                "status": row.status,
            }
        )
