from __future__ import annotations


def theme(request):
    """Expõe o tema salvo para o <html> antes da primeira pintura."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated:
        return {"theme": "claro"}

    preferencia = getattr(usuario, "preferences", None)
    return {"theme": getattr(preferencia, "theme", "claro")}
