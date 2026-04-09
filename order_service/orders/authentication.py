from rest_framework import authentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken


class TokenUser:
    """Objeto usuario mínimo construido desde el payload JWT, sin consulta a BD."""

    is_authenticated = True
    is_active = True

    def __init__(self, user_id: int):
        self.id = user_id
        self.pk = user_id

    def __str__(self):
        return f"TokenUser(id={self.id})"


class RemoteJWTAuthentication(authentication.BaseAuthentication):
    """
    Valida JWTs emitidos por api-usuarios-autenticacion.

    Decodifica el token usando la misma SIGNING_KEY configurada en SIMPLE_JWT
    sin realizar ninguna consulta a la base de datos local.
    El user_id queda disponible en request.user.id.
    """

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).split()

        if not header or header[0].lower() != b'bearer':
            return None  # No hay token — dejar que DEFAULT_PERMISSION_CLASSES decida

        if len(header) != 2:
            raise AuthenticationFailed('Encabezado Authorization inválido.')

        raw_token = header[1]
        try:
            token = AccessToken(raw_token)
        except TokenError as exc:
            raise AuthenticationFailed(str(exc))

        user_id = token.get('user_id')
        if not user_id:
            raise AuthenticationFailed('El token no contiene el claim user_id.')

        # raw_token como str para poder reenviarlo a otros microservicios
        return (TokenUser(user_id), raw_token.decode('utf-8'))

    def authenticate_header(self, request):
        return 'Bearer realm="api_orders"'
