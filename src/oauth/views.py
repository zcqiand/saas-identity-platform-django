"""oauth domain views -- POST /api/v1/oauth/authorize (M04.F03.I01) and
POST /api/v1/oauth/token (M04.F03.I02).

- authorize: protected face (global default IsAuthenticated). Missing/bad Bearer
  -> 401 DRF default body; valid Bearer but no tenant_id claim -> 401
  INVALID_CREDENTIALS envelope (rails decode_bearer! mirror).
- token: anonymous face (AllowAny, rails permitAll chain mirror); errors -> 400
  {code: INVALID_*, message} envelope (TokenError -> envelope_exception_handler).
- authorize response = {code, state} (one-shot ac_<uuid>); token response =
  contract TokenResponse eight keys.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authn.errors import BadRequestError
from oauth.serializers import AuthorizeCodeRequestSerializer, TokenRequestSerializer
from oauth.service import AuthorizeService, TokenService

if TYPE_CHECKING:
    # 短名 idiom（双身份撞 mypy「Source file found twice」，guard.py 同款）；
    # cast 字符串形 runtime 不求值，故不需 runtime import（F401 豁免带理由）
    from auth import Principal  # noqa: F401

_authorize = AuthorizeService()
_token = TokenService()

_AUTHORIZE_REQUIRED = "clientId, redirectUri, responseType, scope and state are required"
_TOKEN_REQUIRED = "grantType and clientId are required"


class AuthorizeView(APIView):
    """POST /api/v1/oauth/authorize -- Bearer principal issues one-shot code."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        payload = request.data
        if not isinstance(payload, dict):
            raise BadRequestError(_AUTHORIZE_REQUIRED)
        ser = AuthorizeCodeRequestSerializer(data=payload)
        if not ser.is_valid():
            raise BadRequestError(_AUTHORIZE_REQUIRED)
        data: dict[str, object] = dict(ser.validated_data)
        body = _authorize.call(data, cast("Principal", request.user))
        return Response(body, status=status.HTTP_200_OK)


class TokenView(APIView):
    """POST /api/v1/oauth/token -- dual grant, anonymous surface (rails mirror)."""

    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        payload = request.data
        if not isinstance(payload, dict):
            raise BadRequestError(_TOKEN_REQUIRED)
        ser = TokenRequestSerializer(data=payload)
        if not ser.is_valid():
            raise BadRequestError(_TOKEN_REQUIRED)
        data: dict[str, object] = dict(ser.validated_data)
        body = _token.call(data)
        return Response(body, status=status.HTTP_200_OK)
