from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from inventory import selectors
from inventory.models import Item, Sale


@pytest.fixture
def cenario(usuario, categoria):
    hoje = timezone.localdate()
    vendido = Item.objects.create(
        user=usuario,
        category=categoria,
        name="SSD",
        cost_cents=10000,
        acquired_on=hoje - timedelta(days=30),
    )
    Sale.objects.create(
        item=vendido,
        price_cents=15000,
        fees_cents=0,
        channel="olx",
        sold_on=hoje,
    )
    Item.objects.create(
        user=usuario,
        category=categoria,
        name="Monitor",
        cost_cents=20000,
        acquired_on=hoje - timedelta(days=10),
    )
    return usuario


@pytest.mark.django_db
def test_metricas_do_dashboard(cenario):
    metricas = selectors.dashboard_metrics(cenario)
    assert metricas.stock_cents == 20000
    assert metricas.stock_count == 1
    assert metricas.realized_profit_cents == 5000
    assert metricas.revenue_cents == 15000
    assert metricas.roi == Decimal("50.00")
    assert metricas.sold_count == 1
    assert metricas.avg_days_held == 30.0


@pytest.mark.django_db
def test_serie_mensal_tem_doze_meses(cenario):
    serie = selectors.monthly_profit(cenario)
    assert len(serie) == 12
    assert serie[-1]["profit"] == 5000
    assert serie[-1]["count"] == 1


@pytest.mark.django_db
def test_roi_por_categoria(cenario):
    linhas = selectors.roi_by_category(cenario)
    assert len(linhas) == 1
    assert linhas[0]["name"] == "PC & Hardware"
    assert linhas[0]["profit"] == 5000
    assert linhas[0]["roi"] == Decimal("50.00")


@pytest.mark.django_db
def test_metricas_sao_isoladas_por_usuario(outro_usuario):
    metricas = selectors.dashboard_metrics(outro_usuario)
    assert metricas.stock_cents == 0
    assert metricas.sold_count == 0
    assert metricas.roi is None
    assert selectors.monthly_profit(outro_usuario)[-1]["profit"] == 0
    assert selectors.roi_by_category(outro_usuario) == []


@pytest.mark.django_db
def test_rosca_de_vendas_por_categoria(cenario):
    vendas = Sale.objects.filter(item__user=cenario)
    linhas = selectors.sales_by_category(vendas)
    assert linhas == [
        {
            "name": "PC & Hardware",
            "color": "#7b2f1b",
            "revenue_cents": 15000,
            "count": 1,
        }
    ]


@pytest.mark.django_db
def test_boxplot_calcula_quartis(cenario, categoria):
    item = Item.objects.get(user=cenario, name="Monitor")
    Sale.objects.create(
        item=item,
        price_cents=25000,
        fees_cents=0,
        channel="olx",
        sold_on=timezone.localdate(),
    )
    # Venda extra que não entra no filtro do boxplot
    fora = Item.objects.create(
        user=cenario,
        category=categoria,
        name="Teclado",
        cost_cents=5000,
        acquired_on=timezone.localdate(),
    )
    Sale.objects.create(
        item=fora,
        price_cents=5000,
        fees_cents=0,
        channel="olx",
        sold_on=timezone.localdate(),
    )

    vendas = Sale.objects.filter(item__user=cenario, price_cents__gte=15000)
    caixas = selectors.sale_price_boxes(vendas, "categoria")
    assert len(caixas) == 1
    caixa = caixas[0]
    assert caixa["label"] == "PC & Hardware"
    assert caixa["count"] == 2
    assert caixa["min"] == 150.0
    assert caixa["q1"] == 175.0
    assert caixa["median"] == 200.0
    assert caixa["q3"] == 225.0
    assert caixa["max"] == 250.0


@pytest.mark.django_db
def test_boxplot_respeita_o_modo_escolhido(cenario, categoria):
    item = Item.objects.get(user=cenario, name="Monitor")
    Sale.objects.create(
        item=item,
        price_cents=25000,
        fees_cents=0,
        channel="olx",
        sold_on=timezone.localdate(),
    )
    vendas = Sale.objects.filter(item__user=cenario)

    geral = selectors.sale_price_boxes(vendas, "geral")
    assert len(geral) == 1
    assert geral[0]["label"] == "Todas as vendas"

    ambos = selectors.sale_price_boxes(vendas, "ambos")
    assert len(ambos) == 2
    assert ambos[0]["label"] == "Todas as vendas"
    assert ambos[1]["label"] == "PC & Hardware"

    por_categoria = selectors.sale_price_boxes(vendas, "categoria")
    assert len(por_categoria) == 1
    assert por_categoria[0]["label"] == "PC & Hardware"
