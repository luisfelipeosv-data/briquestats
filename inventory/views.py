from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from accounts.models import UserPreference

from . import selectors
from .forms import CategoryForm, ItemForm, SaleForm
from .models import Category, Item, Sale
from .money import cents_to_brl, parse_brl_to_cents
from .services import ratio_percent


def _parse_date(valor: str):
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


ORDENS = {
    "recentes": ("-acquired_on", "-id"),
    "antigos": ("acquired_on", "id"),
    "parados": ("acquired_on", "id"),
    "nome": ("name",),
    "custo_maior": ("-cost_cents",),
    "custo_menor": ("cost_cents",),
}


def _preview_context(item: Item, preco: int, taxas: int) -> dict:
    lucro = preco - taxas - item.cost_cents
    return {
        "item": item,
        "preco_cents": preco,
        "taxas_cents": taxas,
        "lucro_cents": lucro,
        "roi": ratio_percent(lucro, item.cost_cents),
        "margem": ratio_percent(lucro, preco),
        "agio": (
            ratio_percent(preco - item.reference_cents, item.reference_cents)
            if item.reference_cents
            else None
        ),
        "valido": preco > 0,
    }


class ItemQuerysetMixin(LoginRequiredMixin):
    def get_queryset(self):
        return Item.objects.filter(user=self.request.user).select_related(
            "category", "sales"
        )


class ItemListView(ItemQuerysetMixin, ListView):
    model = Item
    template_name = "inventory/item_list.html"
    context_object_name = "items"
    paginate_by = 10

    def get_template_names(self):
        if getattr(self.request, "htmx", False):
            return ["inventory/partials/inventory_panel.html"]
        return [self.template_name]

    def get_queryset(self):
        qs = super().get_queryset()

        self.busca = self.request.GET.get("q", "").strip()
        self.status = self.request.GET.get("status", "")
        self.categoria = self.request.GET.get("categoria", "")
        self.ordem = self.request.GET.get("ordem", "recentes")
        self.comprado_de = self.request.GET.get("comprado_de", "").strip()
        self.comprado_ate = self.request.GET.get("comprado_ate", "").strip()

        self.preferencia = UserPreference.for_user(self.request.user)
        visao = self.request.GET.get("visao") or self.preferencia.stock_view
        self.visao = visao if visao in ("lista", "grade") else "lista"

        if self.busca:
            qs = qs.filter(
                Q(name__icontains=self.busca) | Q(notes__icontains=self.busca)
            )
        if self.categoria.isdigit():
            qs = qs.filter(category_id=int(self.categoria))

        inicio = _parse_date(self.comprado_de)
        fim = _parse_date(self.comprado_ate)
        if inicio:
            qs = qs.filter(acquired_on__gte=inicio)
        if fim:
            qs = qs.filter(acquired_on__lte=fim)

        self.qs_sem_status = qs

        if self.status in Item.Status.values:
            qs = qs.filter(status=self.status)

        return qs.order_by(*ORDENS.get(self.ordem, ORDENS["recentes"]))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contagens = self.qs_sem_status.aggregate(
            todos=Count("id"),
            estoque=Count("id", filter=Q(status=Item.Status.IN_STOCK)),
            vendido=Count("id", filter=Q(status=Item.Status.SOLD)),
            arquivado=Count("id", filter=Q(status=Item.Status.ARCHIVED)),
        )
        contexto.update(
            {
                "busca": self.busca,
                "status_atual": self.status,
                "categoria_atual": self.categoria,
                "ordem_atual": self.ordem,
                "comprado_de": self.comprado_de,
                "comprado_ate": self.comprado_ate,
                "visao": self.visao,
                "categorias": Category.objects.filter(user=self.request.user),
                "contagens": contagens,
                "base_query": self._base_query(),
                "filtros_ativos": bool(
                    self.busca
                    or self.categoria
                    or self.status
                    or self.comprado_de
                    or self.comprado_ate
                ),
                "ordens": [
                    ("recentes", "Mais recentes"),
                    ("parados", "Há mais tempo parados"),
                    ("nome", "Nome (A-Z)"),
                    ("custo_maior", "Maior custo"),
                    ("custo_menor", "Menor custo"),
                ],
                "itens_parados": self._get_parados_items(),
            }
        )
        return contexto

    def _base_query(self) -> str:
        params = self.request.GET.copy()
        params.pop("page", None)
        return params.urlencode()

    def _get_parados_items(self) -> list[Item]:
        itens_parados = []
        # Pega o queryset base sem filtros de status/busca para garantir a checagem
        base_qs = self.qs_sem_status

        for item in base_qs:
            # Verifica se o item está em estoque e tem dias_held
            if item.status == Item.Status.IN_STOCK:
                if item.days_held > 14:
                    itens_parados.append(item)
        return itens_parados


class ItemCreateView(LoginRequiredMixin, CreateView):
    model = Item
    form_class = ItemForm
    template_name = "inventory/item_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Novo item"
        contexto["subtitulo"] = "Registre a compra para acompanhar o lucro na venda."
        contexto["cores"] = Category.COLOR_CHOICES
        return contexto

    def form_valid(self, form):
        form.instance.user = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, "Item adicionado ao inventário.")
        return response


class ItemUpdateView(ItemQuerysetMixin, UpdateView):
    model = Item
    form_class = ItemForm
    template_name = "inventory/item_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Editar item"
        contexto["subtitulo"] = (
            "Ajuste os dados da compra. A venda é registrada à parte."
        )
        contexto["cores"] = Category.COLOR_CHOICES
        return contexto

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Item atualizado.")
        return response


class ItemDetailView(ItemQuerysetMixin, DetailView):
    model = Item
    template_name = "inventory/item_detail.html"
    context_object_name = "item"


@login_required
@require_POST
def item_archive(request, pk: int):
    item = get_object_or_404(Item, pk=pk, user=request.user)
    if item.is_sold:
        messages.error(request, "Não é possível arquivar um item já vendido.")
    else:
        item.status = Item.Status.ARCHIVED
        item.save(update_fields=["status", "updated_at"])
        messages.success(request, "Item arquivado.")
    return redirect(item)


@login_required
@require_POST
def item_unarchive(request, pk: int):
    item = get_object_or_404(Item, pk=pk, user=request.user)
    if item.status == Item.Status.ARCHIVED:
        item.status = Item.Status.IN_STOCK
        item.save(update_fields=["status", "updated_at"])
        messages.success(request, "Item voltou para o estoque.")
    return redirect(item)


@login_required
@require_POST
def item_delete(request, pk: int):
    item = get_object_or_404(Item, pk=pk, user=request.user)
    nome = item.name
    vendido = item.is_sold
    item.delete()
    if vendido:
        messages.warning(
            request,
            f"“{nome}” foi removido. A venda saiu do histórico e as métricas "
            "de lucro e ROI foram recalculadas.",
        )
    else:
        messages.success(request, f"“{nome}” foi removido do inventário.")
    return redirect("item_list")


# ---------------------------------------------------------------------------
# Vendas
# ---------------------------------------------------------------------------
@login_required
def sale_create(request, pk: int):
    item = get_object_or_404(
        Item.objects.select_related("category"), pk=pk, user=request.user
    )

    if item.sale is not None:
        messages.info(request, "Este item já foi vendido.")
        return redirect(item)

    if request.method == "POST":
        form = SaleForm(request.POST, item=item)
        preco = parse_brl_to_cents(request.POST.get("price_cents")) or 0
        taxas = parse_brl_to_cents(request.POST.get("fees_cents")) or 0

        if form.is_valid():
            sale = form.save(commit=False)
            sale.item = item
            sale.save()
            messages.success(
                request,
                f"Venda registrada: lucro de {cents_to_brl(sale.profit_cents)}.",
            )
            if getattr(request, "htmx", False):
                resposta = HttpResponse(status=200)
                resposta["HX-Redirect"] = reverse("item_detail", args=[item.pk])
                return resposta
            return redirect(item)
    else:
        form = SaleForm(item=item, initial={"sold_on": timezone.localdate()})
        preco = item.reference_cents or 0
        taxas = 0

    contexto = {
        "item": item,
        "form": form,
        "acao": reverse("sale_create", args=[item.pk]),
        "titulo_modal": "Registrar venda",
        "rotulo_botao": "Confirmar venda",
    }
    contexto.update(_preview_context(item, preco, taxas))

    if getattr(request, "htmx", False):
        return render(request, "inventory/partials/sale_modal.html", contexto)
    return render(request, "inventory/sale_form.html", contexto)


@login_required
def sale_update(request, pk: int):
    sale = get_object_or_404(
        Sale.objects.select_related("item", "item__category"),
        pk=pk,
        item__user=request.user,
    )
    item = sale.item

    if request.method == "POST":
        form = SaleForm(request.POST, item=item, instance=sale)
        preco = parse_brl_to_cents(request.POST.get("price_cents")) or 0
        taxas = parse_brl_to_cents(request.POST.get("fees_cents")) or 0

        if form.is_valid():
            form.save()
            messages.success(request, "Venda atualizada. O lucro e o ROI foram recalculados.")
            destino = request.POST.get("next") or ""
            if not url_has_allowed_host_and_scheme(
                destino,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                destino = item.get_absolute_url()
            if getattr(request, "htmx", False):
                resposta = HttpResponse(status=200)
                resposta["HX-Redirect"] = destino
                return resposta
            return redirect(destino)
    else:
        form = SaleForm(item=item, instance=sale)
        preco = sale.price_cents
        taxas = sale.fees_cents

    destino = request.POST.get("next") or request.GET.get("next") or ""
    contexto = {
        "item": item,
        "sale": sale,
        "form": form,
        "acao": reverse("sale_update", args=[sale.pk]),
        "proximo": destino,
        "titulo_modal": "Editar venda",
        "rotulo_botao": "Salvar alterações",
    }
    contexto.update(_preview_context(item, preco, taxas))

    if getattr(request, "htmx", False):
        return render(request, "inventory/partials/sale_modal.html", contexto)
    return render(request, "inventory/sale_form.html", contexto)


@login_required
@require_POST
def sale_preview(request, pk: int):
    item = get_object_or_404(Item, pk=pk, user=request.user)
    preco = parse_brl_to_cents(request.POST.get("price_cents")) or 0
    taxas = parse_brl_to_cents(request.POST.get("fees_cents")) or 0
    return render(
        request,
        "inventory/partials/sale_preview.html",
        _preview_context(item, preco, taxas),
    )


class SaleListView(LoginRequiredMixin, ListView):
    model = Sale
    template_name = "inventory/sale_list.html"
    context_object_name = "sales"
    paginate_by = 15

    def get_template_names(self):
        if getattr(self.request, "htmx", False):
            return ["inventory/partials/sales_panel.html"]
        return [self.template_name]

    def get_queryset(self):
        qs = (
            Sale.objects.filter(item__user=self.request.user)
            .select_related("item", "item__category")
        )

        self.busca = self.request.GET.get("q", "").strip()
        self.categoria = self.request.GET.get("categoria", "")
        self.de = self.request.GET.get("de", "").strip()
        self.ate = self.request.GET.get("ate", "").strip()

        self.preferencia = UserPreference.for_user(self.request.user)
        visao = self.request.GET.get("visao") or self.preferencia.sales_view
        self.visao = visao if visao in ("lista", "grade") else "lista"

        if self.busca:
            qs = qs.filter(item__name__icontains=self.busca)
        if self.categoria.isdigit():
            qs = qs.filter(item__category_id=int(self.categoria))

        inicio = _parse_date(self.de)
        fim = _parse_date(self.ate)
        if inicio:
            qs = qs.filter(sold_on__gte=inicio)
        if fim:
            qs = qs.filter(sold_on__lte=fim)

        self.qs_filtrado = qs
        return qs.order_by("-sold_on", "-id")

    def _base_query(self) -> str:
        params = self.request.GET.copy()
        params.pop("page", None)
        return params.urlencode()

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        por_categoria = selectors.sales_by_category(self.qs_filtrado)
        caixas = selectors.sale_price_boxes(
            self.qs_filtrado, self.preferencia.boxplot_mode
        )

        contexto.update(
            {
                "resumo": selectors.sales_metrics(self.qs_filtrado),
                "busca": self.busca,
                "categoria_atual": self.categoria,
                "de": self.de,
                "ate": self.ate,
                "visao": self.visao,
                "categorias": Category.objects.filter(user=self.request.user),
                "base_query": self._base_query(),
                "tem_vendas": self.qs_filtrado.exists(),
                "filtros_ativos": bool(
                    self.busca or self.categoria or self.de or self.ate
                ),
                "boxplot_mode": self.preferencia.boxplot_mode,
                "chart_data": {
                    "categories": {
                        "labels": [linha["name"] for linha in por_categoria],
                        "revenue": [
                            round(linha["revenue_cents"] / 100, 2)
                            for linha in por_categoria
                        ],
                        "count": [linha["count"] for linha in por_categoria],
                        "colors": [linha["color"] for linha in por_categoria],
                    },
                    "boxes": caixas,
                    "animate": self.preferencia.chart_animations,
                },
            }
        )
        return contexto


@login_required
@require_POST
def sale_delete(request, pk: int):
    sale = get_object_or_404(Sale, pk=pk, item__user=request.user)
    item = sale.item
    sale.delete()
    messages.success(
        request, f"Venda de “{item.name}” desfeita. O item voltou ao estoque."
    )
    return redirect(item)


# ---------------------------------------------------------------------------
# Categorias
# ---------------------------------------------------------------------------
@login_required
def category_list(request):
    form = CategoryForm(request.POST or None, user=request.user)

    if request.method == "POST" and form.is_valid():
        categoria = form.save(commit=False)
        categoria.user = request.user
        categoria.save()
        messages.success(request, f"Categoria “{categoria.name}” criada.")
        return redirect("category_list")

    categorias = (
        Category.objects.filter(user=request.user)
        .annotate(
            total=Count("items"),
            em_estoque=Count("items", filter=Q(items__status=Item.Status.IN_STOCK)),
        )
        .order_by("name")
    )

    contexto = {
        "form": form,
        "categorias": categorias,
        "resumo": selectors.dashboard_metrics(request.user),
    }
    return render(request, "inventory/category_list.html", contexto)


@login_required
def category_update(request, pk: int):
    categoria = get_object_or_404(Category, pk=pk, user=request.user)
    form = CategoryForm(request.POST or None, instance=categoria, user=request.user)

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Categoria atualizada.")
        if getattr(request, "htmx", False):
            resposta = HttpResponse(status=200)
            resposta["HX-Redirect"] = reverse("category_list")
            return resposta
        return redirect("category_list")

    contexto = {"categoria": categoria, "form": form}
    if getattr(request, "htmx", False):
        return render(request, "inventory/partials/category_modal.html", contexto)
    return render(request, "inventory/category_form.html", contexto)


@login_required
@require_POST
def category_quick_create(request):
    """Cria uma categoria a partir do formulário de item (resposta JSON)."""
    form = CategoryForm(request.POST, user=request.user)

    if not form.is_valid():
        erros = {
            campo: [erro["message"] for erro in lista]
            for campo, lista in form.errors.get_json_data().items()
        }
        return JsonResponse({"errors": erros}, status=400)

    categoria = form.save(commit=False)
    categoria.user = request.user
    categoria.save()
    return JsonResponse(
        {
            "id": categoria.pk,
            "name": categoria.name,
            "color": categoria.color,
        }
    )


@login_required
@require_POST
def category_delete(request, pk: int):
    categoria = get_object_or_404(Category, pk=pk, user=request.user)
    nome = categoria.name
    categoria.delete()  # itens ficam sem categoria (SET_NULL)
    messages.success(request, f"Categoria “{nome}” removida.")
    return redirect("category_list")
