"""Cabeçalhos de segurança que o Django não traz prontos (na versão 5.2 LTS não há CSP embutida)."""

# Política de segurança de conteúdo: a interface só carrega scripts, fontes, imagens e conexões da própria
# origem (a casca do React não tem script inline). 'unsafe-inline' só em estilos: o React usa o atributo style.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' https://apis.google.com https://accounts.google.com; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https://*.google.com https://*.googleusercontent.com; "
    "font-src 'self'; "
    "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com; "
    "frame-src https://docs.google.com https://drive.google.com https://accounts.google.com; "
    "object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)
# A documentação interativa (só existe fora de produção) carrega scripts de CDN e tem script inline.
PATHS_WITHOUT_CSP = ("/docs", "/openapi.json")


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith(PATHS_WITHOUT_CSP) and "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        # Declara que a aplicação não usa câmera, microfone nem geolocalização,
        # mesmo que o navegador ofereça acesso implícito à origem.
        if "Permissions-Policy" not in response:
            response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response
