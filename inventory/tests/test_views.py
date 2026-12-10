import io
import re
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from inventory.models import Category, Item, Sale


def test_paginas_exigem_login(client):
    for url in ["/", "/itens/", "/vendas/", "/categorias/", "/itens/novo/"]:
        resposta = client.get(url)
        assert resposta.status_code == 302
        assert "/entrar/" in resposta["Location"]


def test_dashboard_abre(cliente):
    assert cliente.get("/").status_code == 200


def test_cria_item_com_moeda_brasileira(cliente, usuario, categoria):
    resposta = cliente.post(
        reverse("item_create"),
        {
            "name": "Air Fryer Mondial",
            "category": categoria.pk,
            "condition": "usado",
            "cost_cents": "R$ 180,00",
            "reference_cents": "320,00",
            "acquired_on": "2026-01-10",
            "notes": "",
        },
    )
    assert resposta.status_code == 302
    item = Item.objects.get(name="Air Fryer Mondial")
    assert item.user == usuario
    assert item.cost_cents == 18000
    assert item.status == Item.Status.IN_STOCK


def test_venda_marca_item_e_calcula_metricas(cliente, item):
    resposta = cliente.post(
        reverse("sale_create", args=[item.pk]),
        {
            "price_cents": "450,00",
            "fees_cents": "20,00",
            "channel": "olx",
            "sold_on": "2026-02-01",
        },
    )
    assert resposta.status_code == 302
    item.refresh_from_db()
    assert item.status == Item.Status.SOLD
    venda = Sale.objects.get(item=item)
    assert venda.profit_cents == 15000  # 45000 - 2000 - 28000
    assert venda.roi == Decimal("53.57")


def test_nao_vende_item_antes_da_aquisicao(cliente, item):
    cliente.post(
        reverse("sale_create", args=[item.pk]),
        {
            "price_cents": "450,00",
            "fees_cents": "0,00",
            "channel": "olx",
            "sold_on": "2025-12-01",
        },
    )
    item.refresh_from_db()
    assert item.status == Item.Status.IN_STOCK
    assert not Sale.objects.filter(item=item).exists()


def test_desfazer_venda_devolve_ao_estoque(cliente, item):
    cliente.post(
        reverse("sale_create", args=[item.pk]),
        {
            "price_cents": "450,00",
            "fees_cents": "0,00",
            "channel": "olx",
            "sold_on": "2026-02-01",
        },
    )
    venda = Sale.objects.get(item=item)
    cliente.post(reverse("sale_delete", args=[venda.pk]))
    item.refresh_from_db()
    assert item.status == Item.Status.IN_STOCK
    assert not Sale.objects.filter(item=item).exists()


def test_remove_item_vendido_com_aviso(cliente, item):
    Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 1),
    )
    resposta = cliente.post(reverse("item_delete", args=[item.pk]), follow=True)
    assert not Item.objects.filter(pk=item.pk).exists()
    assert not Sale.objects.filter(item_id=item.pk).exists()
    assert "métricas" in resposta.content.decode()


def test_remove_item_nao_vendido(cliente, item):
    cliente.post(reverse("item_delete", args=[item.pk]))
    assert not Item.objects.filter(pk=item.pk).exists()


def test_usuario_nao_acessa_item_de_outro(cliente, outro_usuario, item):
    outro_item = Item.objects.create(
        user=outro_usuario,
        name="Item secreto",
        cost_cents=1000,
        acquired_on=date(2026, 1, 1),
    )
    assert cliente.get(reverse("item_detail", args=[outro_item.pk])).status_code == 404
    assert cliente.get(reverse("item_update", args=[outro_item.pk])).status_code == 404

    listagem = cliente.get(reverse("item_list"))
    assert b"Item secreto" not in listagem.content


def test_usuario_nao_vende_item_de_outro(cliente, outro_usuario):
    alheio = Item.objects.create(
        user=outro_usuario,
        name="Item do Bruno",
        cost_cents=1000,
        acquired_on=date(2026, 1, 1),
    )
    resposta = cliente.post(
        reverse("sale_create", args=[alheio.pk]),
        {
            "price_cents": "1,00",
            "fees_cents": "0,00",
            "channel": "olx",
            "sold_on": "2026-02-01",
        },
    )
    assert resposta.status_code == 404
    assert not Sale.objects.filter(item=alheio).exists()


def test_filtro_de_busca(cliente, usuario, item):
    Item.objects.create(
        user=usuario,
        name="Geladeira Consul",
        cost_cents=90000,
        acquired_on=date(2026, 1, 1),
    )
    resposta = cliente.get(reverse("item_list"), {"q": "geladeira"})
    assert b"Geladeira Consul" in resposta.content
    assert b"SSD 1TB" not in resposta.content


def test_filtro_por_status(cliente, item):
    Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 1),
    )
    resposta = cliente.get(reverse("item_list"), {"status": "estoque"})
    assert b"SSD 1TB" not in resposta.content

    resposta = cliente.get(reverse("item_list"), {"status": "vendido"})
    assert b"SSD 1TB" in resposta.content


def test_htmx_devolve_apenas_o_painel(cliente, item):
    resposta = cliente.get(reverse("item_list"), HTTP_HX_REQUEST="true")
    assert resposta.status_code == 200
    assert b"<html" not in resposta.content
    assert b'id="inventory-panel"' in resposta.content


@pytest.mark.django_db
def test_preview_de_venda(cliente, item):
    resposta = cliente.post(
        reverse("sale_preview", args=[item.pk]),
        {"price_cents": "450,00", "fees_cents": "20,00"},
        HTTP_HX_REQUEST="true",
    )
    assert resposta.status_code == 200
    assert b"150,00" in resposta.content  # lucro 450 - 20 - 280


def test_cria_categoria(cliente, usuario):
    cliente.post(reverse("category_list"), {"name": "Automotivo", "color": "ambar"})
    assert usuario.categories.filter(name="Automotivo").exists()


def test_categoria_de_outro_usuario_da_404(cliente, outro_usuario):
    from inventory.models import Category

    alheia = Category.objects.create(user=outro_usuario, name="Alheia")
    assert cliente.get(reverse("category_update", args=[alheia.pk])).status_code == 404


def test_health(client):
    resposta = client.get("/health/")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# Fotos e cadastro pessoal
# ---------------------------------------------------------------------------
def _foto(nome="foto.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(nome, buffer.getvalue(), content_type="image/png")


def test_cria_item_com_foto(cliente, categoria, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    resposta = cliente.post(
        reverse("item_create"),
        {
            "name": "Bicicleta urbana",
            "category": categoria.pk,
            "condition": "usado",
            "cost_cents": "600,00",
            "reference_cents": "900,00",
            "acquired_on": "2026-01-10",
            "notes": "Quadro novo, revisada.",
            "image": _foto(),
        },
    )
    assert resposta.status_code == 302

    item = Item.objects.get(name="Bicicleta urbana")
    assert item.notes == "Quadro novo, revisada."
    assert item.image.name.startswith("items/")
    assert item.image.url.startswith("/media/items/")
    assert (tmp_path / item.image.name).exists()


def test_cadastro_fecha_depois_da_primeira_conta(client, db):
    assert client.get(reverse("signup")).status_code == 200

    resposta = client.post(
        reverse("signup"),
        {
            "username": "luis",
            "email": "luis@example.com",
            "password1": "Xk9!pq2Lmz7#",
            "password2": "Xk9!pq2Lmz7#",
        },
    )
    assert resposta.status_code == 302
    assert User.objects.filter(username="luis").exists()

    client.logout()
    resposta = client.get(reverse("signup"))
    assert resposta.status_code == 302
    assert reverse("login") in resposta["Location"]


def test_conta_demo_nao_fecha_o_cadastro(client, db):
    User.objects.create_user(username="demo", password="senha-demo-123")
    assert client.get(reverse("signup")).status_code == 200


def test_cadastro_recusa_nome_demo(client, db):
    resposta = client.post(
        reverse("signup"),
        {
            "username": "demo",
            "email": "",
            "password1": "Xk9!pq2Lmz7#",
            "password2": "Xk9!pq2Lmz7#",
        },
    )
    assert resposta.status_code == 200
    assert not User.objects.filter(username__iexact="demo").exists()


# ---------------------------------------------------------------------------
# Preferências, filtros e visualizações
# ---------------------------------------------------------------------------
def test_login_usa_campos_estilizados_e_olho_da_senha(client, db):
    resposta = client.get(reverse("login"))
    assert b"rounded-xl border border-sand-300" in resposta.content
    assert b"data-password-toggle" in resposta.content


def test_preferencias_salvam(cliente, usuario):
    from accounts.models import UserPreference

    resposta = cliente.post(
        reverse("preferences"),
        {
            "boxplot_mode": "ambos",
            "stock_view": "grade",
            "sales_view": "grade",
        },
    )
    assert resposta.status_code == 302
    preferencia = UserPreference.objects.get(user=usuario)
    assert preferencia.boxplot_mode == "ambos"
    assert preferencia.stock_view == "grade"
    assert preferencia.sales_view == "grade"
    assert preferencia.chart_animations is False


def test_preferencia_define_visao_inicial(cliente, usuario, item):
    from accounts.models import UserPreference

    UserPreference.objects.update_or_create(
        user=usuario, defaults={"stock_view": "grade"}
    )
    resposta = cliente.get(reverse("item_list"))
    assert b'data-view="grade"' in resposta.content


def test_filtro_estoque_por_data_de_compra(cliente, usuario, item):
    Item.objects.create(
        user=usuario,
        name="Item antigo",
        cost_cents=1000,
        acquired_on=date(2025, 1, 1),
    )
    resposta = cliente.get(
        reverse("item_list"),
        {"comprado_de": "2025-12-01", "comprado_ate": "2026-12-31"},
    )
    assert b"SSD 1TB" in resposta.content
    assert b"Item antigo" not in resposta.content


def test_estoque_em_grade(cliente, item):
    resposta = cliente.get(reverse("item_list"), {"visao": "grade"})
    assert b'data-view="grade"' in resposta.content
    assert b"SSD 1TB" in resposta.content


def test_filtros_de_vendas_por_nome_categoria_e_periodo(
    cliente, usuario, categoria, item
):
    Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 10),
    )
    outro = Item.objects.create(
        user=usuario,
        name="Geladeira Consul",
        cost_cents=90000,
        acquired_on=date(2026, 1, 1),
    )
    Sale.objects.create(
        item=outro,
        price_cents=120000,
        fees_cents=0,
        channel="feira",
        sold_on=date(2026, 3, 5),
    )

    busca = cliente.get(reverse("sale_list"), {"q": "ssd"})
    assert b"SSD 1TB" in busca.content
    assert b"Geladeira Consul" not in busca.content

    categoria_filtro = cliente.get(
        reverse("sale_list"), {"categoria": categoria.pk}
    )
    assert b"SSD 1TB" in categoria_filtro.content
    assert b"Geladeira Consul" not in categoria_filtro.content

    periodo = cliente.get(
        reverse("sale_list"), {"de": "2026-02-01", "ate": "2026-02-28"}
    )
    assert b"SSD 1TB" in periodo.content
    assert b"Geladeira Consul" not in periodo.content


def test_vendas_em_grade_e_com_dados_dos_graficos(cliente, item):
    Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 10),
    )
    resposta = cliente.get(reverse("sale_list"), {"visao": "grade"})
    assert b'data-view="grade"' in resposta.content
    assert b'id="sales-chart-data"' in resposta.content
    assert b"chart-sales-boxplot" in resposta.content


def test_categoria_rapida_cria_e_devolve_json(cliente, usuario):
    resposta = cliente.post(
        reverse("category_quick_create"),
        {"name": "Ferramentas", "color": "verde"},
        HTTP_HX_REQUEST="true",
    )
    assert resposta.status_code == 200
    assert resposta.json()["name"] == "Ferramentas"
    assert usuario.categories.filter(name="Ferramentas").exists()


def test_categoria_rapida_recusa_nome_duplicado(cliente, categoria):
    resposta = cliente.post(
        reverse("category_quick_create"),
        {"name": "pc & hardware", "color": "azul"},
    )
    assert resposta.status_code == 400
    assert "name" in resposta.json()["errors"]


def test_formulario_item_nao_envia_nome_duplicado_da_categoria_rapida(cliente):
    html = cliente.get(reverse("item_create")).content.decode()
    campo = re.search(r'<input[^>]*id="quick-category-name"[^>]*>', html)
    assert campo is not None
    assert 'name="name"' not in campo.group(0)
    # Um required dentro do painel escondido bloqueia o envio do formulário.
    assert "required" not in campo.group(0)


def test_preferencias_salvam_tema_e_aplicam_no_html(cliente, usuario):
    from accounts.models import UserPreference

    resposta = cliente.post(
        reverse("preferences"),
        {
            "theme": "escuro",
            "boxplot_mode": "categoria",
            "stock_view": "lista",
            "sales_view": "lista",
        },
    )
    assert resposta.status_code == 302
    assert UserPreference.objects.get(user=usuario).theme == "escuro"

    html = cliente.get(reverse("dashboard")).content.decode()
    assert 'data-theme="escuro"' in html


def test_comecar_do_zero_exige_confirmacao_e_limpa_dados(
    cliente, usuario, item, categoria
):
    from accounts.models import UserPreference

    Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 1),
    )
    UserPreference.for_user(usuario)

    cliente.post(reverse("reset_data"), {})
    assert Item.objects.filter(user=usuario).exists()

    resposta = cliente.post(reverse("reset_data"), {"confirmo": "sim"}, follow=True)
    assert resposta.status_code == 200
    assert not Item.objects.filter(user=usuario).exists()
    assert not Category.objects.filter(user=usuario).exists()
    assert not Sale.objects.filter(item__user=usuario).exists()
    assert User.objects.filter(pk=usuario.pk).exists()
    assert UserPreference.objects.filter(user=usuario).exists()


def test_editar_venda_atualiza_valores_e_metricas(cliente, item):
    venda = Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 1),
    )

    resposta = cliente.post(
        reverse("sale_update", args=[venda.pk]),
        {
            "price_cents": "500,00",
            "fees_cents": "10,00",
            "channel": "mercado_livre",
            "sold_on": "2026-02-02",
        },
    )
    assert resposta.status_code == 302

    venda.refresh_from_db()
    assert venda.price_cents == 50000
    assert venda.fees_cents == 1000
    assert venda.channel == "mercado_livre"
    assert venda.sold_on == date(2026, 2, 2)

    item.refresh_from_db()
    assert item.status == Item.Status.SOLD

    modal = cliente.get(
        reverse("sale_update", args=[venda.pk]), HTTP_HX_REQUEST="true"
    )
    assert modal.status_code == 200
    assert b"Editar venda" in modal.content


def test_nao_edita_venda_de_outro_usuario(cliente, outro_usuario):
    alheio = Item.objects.create(
        user=outro_usuario,
        name="Item do Bruno",
        cost_cents=1000,
        acquired_on=date(2026, 1, 1),
    )
    venda = Sale.objects.create(
        item=alheio,
        price_cents=2000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 1),
    )
    resposta = cliente.get(reverse("sale_update", args=[venda.pk]))
    assert resposta.status_code == 404


def test_vendas_e_detalhe_oferecem_editar_em_vez_de_desfazer(cliente, item):
    Sale.objects.create(
        item=item,
        price_cents=45000,
        fees_cents=0,
        channel="olx",
        sold_on=date(2026, 2, 1),
    )
    vendas = cliente.get(reverse("sale_list")).content.decode()
    detalhe = cliente.get(reverse("item_detail", args=[item.pk])).content.decode()

    assert "Editar" in vendas
    assert "Desfazer" not in vendas
    assert "Editar venda" in detalhe
    assert "Desfazer venda" not in detalhe
