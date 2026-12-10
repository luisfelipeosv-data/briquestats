from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView

from inventory.demo import DEMO_USERNAME, ensure_demo_user

from .forms import BriqueLoginForm, PreferencesForm, SignupForm
from .models import UserPreference

BACKEND = "django.contrib.auth.backends.ModelBackend"


def signup_aberto() -> bool:
    """O cadastro fecha assim que a primeira conta real for criada."""
    return not (
        get_user_model().objects.exclude(username__iexact=DEMO_USERNAME).exists()
    )


class BriqueLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = BriqueLoginForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["signup_aberto"] = signup_aberto()
        return contexto


class SignupView(CreateView):
    form_class = SignupForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("dashboard")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        if not signup_aberto():
            messages.info(
                request,
                "O cadastro está fechado. Entre com sua conta ou explore a conta demo.",
            )
            return redirect("login")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        resposta = super().form_valid(form)
        login(self.request, self.object, backend=BACKEND)
        messages.success(
            self.request,
            f"Bem-vindo ao BriqueStats, {self.object.username}! Comece cadastrando seu primeiro item.",
        )
        return resposta


@login_required
def preferences(request):
    preferencia = UserPreference.for_user(request.user)
    form = PreferencesForm(request.POST or None, instance=preferencia)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Preferências atualizadas.")
        return redirect("preferences")

    return render(
        request,
        "accounts/preferences.html",
        {"form": form, "preferencia": preferencia},
    )


@login_required
@require_POST
def reset_data(request):
    """Zera o inventário e as vendas da conta, mantendo o usuário e o tema."""
    if request.POST.get("confirmo") != "sim":
        messages.error(
            request,
            "Confirme que entende o impacto antes de começar do zero.",
        )
        return redirect("preferences")

    request.user.items.all().delete()
    request.user.categories.all().delete()
    messages.success(
        request,
        "Pronto! Seu inventário, suas vendas e suas categorias foram zerados.",
    )
    return redirect("dashboard")


@require_POST
def demo_login(request):
    usuario = ensure_demo_user()
    login(request, usuario, backend=BACKEND)
    messages.info(
        request,
        "Você está na conta demo. Fique à vontade para criar, vender e editar — "
        "os dados são fictícios.",
    )
    return redirect("dashboard")
