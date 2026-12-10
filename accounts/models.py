from __future__ import annotations

from django.conf import settings
from django.db import models


class UserPreference(models.Model):
    """Preferências por usuário para a interface."""

    class BoxplotMode(models.TextChoices):
        CATEGORY = "categoria", "Por categoria"
        GENERAL = "geral", "Geral"
        BOTH = "ambos", "Ambos"

    class ViewMode(models.TextChoices):
        LIST = "lista", "Lista"
        GRID = "grade", "Grade"

    class Theme(models.TextChoices):
        LIGHT = "claro", "Claro"
        DARK = "escuro", "Escuro"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preferences",
    )
    boxplot_mode = models.CharField(
        "boxplot de preços",
        max_length=20,
        choices=BoxplotMode.choices,
        default=BoxplotMode.CATEGORY,
    )
    stock_view = models.CharField(
        "visualização do estoque",
        max_length=10,
        choices=ViewMode.choices,
        default=ViewMode.LIST,
    )
    sales_view = models.CharField(
        "visualização de vendas",
        max_length=10,
        choices=ViewMode.choices,
        default=ViewMode.LIST,
    )
    chart_animations = models.BooleanField("animações dos gráficos", default=True)
    theme = models.CharField(
        "tema",
        max_length=10,
        choices=Theme.choices,
        default=Theme.LIGHT,
    )

    class Meta:
        verbose_name = "preferência"
        verbose_name_plural = "preferências"

    def __str__(self) -> str:
        return f"Preferências de {self.user}"

    @classmethod
    def for_user(cls, user) -> UserPreference:
        preferencia, _ = cls.objects.get_or_create(user=user)
        return preferencia
