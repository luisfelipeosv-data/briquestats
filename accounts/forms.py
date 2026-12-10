from __future__ import annotations

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from config.ui import StyledFormMixin
from inventory.demo import DEMO_USERNAME

from .models import UserPreference


class BriqueLoginForm(StyledFormMixin, AuthenticationForm):
    """Login com o mesmo design system dos demais formulários."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update(
            {
                "autocomplete": "username",
                "autocapitalize": "none",
                "spellcheck": "false",
                "placeholder": "seu usuário",
            }
        )
        self.fields["password"].widget.attrs.update(
            {
                "autocomplete": "current-password",
                "placeholder": "sua senha",
            }
        )


class SignupForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(
        label="E-mail",
        required=False,
        help_text="Opcional, mas ajuda a recuperar o acesso.",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
        labels = {"username": "Nome de usuário"}
        widgets = {
            "username": forms.TextInput(
                attrs={"autofocus": True, "autocomplete": "username"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Senha"
        self.fields["password2"].label = "Confirme a senha"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"

    def clean_username(self):
        username = self.cleaned_data["username"]
        if username.lower() == DEMO_USERNAME:
            raise ValidationError("Este nome de usuário é reservado para a demo.")
        return username

    def save(self, commit: bool = True):
        usuario = super().save(commit=False)
        usuario.email = self.cleaned_data.get("email", "")
        if commit:
            usuario.save()
        return usuario


class PreferencesForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = UserPreference
        fields = [
            "theme",
            "boxplot_mode",
            "stock_view",
            "sales_view",
            "chart_animations",
        ]
        widgets = {"theme": forms.HiddenInput}
        labels = {
            "theme": "Tema da interface",
            "boxplot_mode": "Boxplot de preços de venda",
            "stock_view": "Visualização padrão do estoque",
            "sales_view": "Visualização padrão das vendas",
            "chart_animations": "Animar gráficos ao abrir",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # O switch envia o tema, mas formulários antigos/sem o campo devem
        # continuar válidos e preservar a preferência já salva.
        self.fields["theme"].required = False

    def clean_theme(self):
        return (
            self.cleaned_data.get("theme")
            or getattr(self.instance, "theme", "")
            or UserPreference.Theme.LIGHT
        )
