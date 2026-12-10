# BriqueStats — documentação do projeto

> Como o BriqueStats foi pensado, como está hoje e como este processo vem sendo
> conduzido na prática.
>
> Documento vivo: descreve o estado do repositório em **09/12/2026**, após o
> commit `003635b`.

---

## 1. O que é o BriqueStats

O BriqueStats é um sistema pessoal de gestão de inventário e lucratividade para
quem compra peças para revender. A pergunta central não é "quanto tem na conta?",
mas sim:

- Quanto de capital está **parado no estoque**?
- Qual **categoria** realmente dá lucro?
- Quanto tempo cada peça leva para **girar**?
- Comprei barato em relação ao mercado? Vendi bem?

O produto é uma aplicação web renderizada no servidor, de uso pessoal, com
isolamento total de dados por conta. Não é um ERP e não pretende ser: o escopo é
o ciclo **comprar → cadastrar → vender → analisar**.

---

## 2. Estado atual (resumo executivo)

| Item | Situação |
|---|---|
| Funcionalidades do README | Implementadas |
| Testes automatizados | **87 passando** |
| Lint (`ruff`) | Limpo |
| `manage.py check` | Sem problemas |
| Migrations | Aplicadas e sem pendências |
| CSS | Recompilado e versionado |
| Tema claro/escuro | Implementado, persistido por conta |
| Edição de venda | Implementada no lugar de "desfazer" |
| "Começar do zero" | Implementado com confirmação |
| Ajuda contextual nos gráficos | Implementada nos 4 gráficos |
| Commit da rodada | `003635b` — *feat: repaginação visual e novas preferências de uso* |

Ponto de atenção conhecido: existe um `inventory/item_list.html` na raiz do app
que **não é usado** pelo Django (o template real é
`templates/inventory/item_list.html`). Ele ficou de fora do commit e pode ser
removido.

---

## 3. Stack e por que cada peça está aqui

| Camada | Tecnologia | Papel |
|---|---|---|
| Backend | Django 6 | rotas, ORM, autenticação, templates |
| Interatividade | HTMX 2 | filtros, modais, preview de venda sem SPA |
| Estilo | Tailwind CSS 4 (CLI standalone) | design system sem Node |
| Gráficos | Chart.js 4.6.2 (vendorizado) | rosca, barras e boxplot |
| Banco (dev) | SQLite | zero configuração |
| Banco (prod) | PostgreSQL | via `DATABASE_URL` |
| Testes | pytest + pytest-django | domínio + views |
| Lint | ruff | estilo e imports |
| Deploy | Railway | `collectstatic` + `migrate` |

### Decisões estruturais

1. **Django + HTMX em vez de SPA.** Menos superfície, sem bundler, sem API
   separada e sem estado duplicado no cliente.
2. **Tailwind via binário standalone.** Não exige Node no ambiente; o CSS
   compilado é versionado para o deploy não depender de build de front-end.
3. **Chart.js vendorizado.** Sem CDN em produção e sem dependência de rede em
   runtime.
4. **Sem framework de front-end.** O JavaScript é organizado em IIFEs
   (`app.js` e `charts.js`) e só cuida do que o servidor não consegue fazer:
   animação, preview instantâneo, temas e gráficos.

---

## 4. Arquitetura de pastas

```text
briquestats/
├── config/                 # settings, urls raiz, views de erro, ui.py
├── accounts/               # login, cadastro, preferências, tema, reset
├── inventory/
│   ├── models.py           # Category, Item, Sale
│   ├── money.py            # parsing/formatação de BRL em centavos
│   ├── services.py         # cálculos puros, sem banco
│   ├── selectors.py        # agregações, séries e boxplot
│   ├── forms.py            # BRLCentsField e formulários
│   ├── views.py            # CRUD, venda, edição, categorias
│   ├── demo.py             # dados fictícios da conta demo
│   └── tests/              # money, services, selectors, forms, views
├── dashboard/              # painel e dados dos gráficos
├── templates/              # base, parciais HTMX, erros
├── static/                 # css compilado, js, vendor
├── theme/input.css         # fonte do Tailwind (tokens + overrides)
├── bin/tailwindcss         # binário standalone (não versionado)
├── run.sh                  # atalho sem make
└── Makefile                # setup, run, css, test, lint...
```

### Camadas do domínio

- **`models.py`** guarda estrutura e regras que precisam do banco (status do item
  muda ao salvar/apagar uma venda, por exemplo).
- **`services.py`** concentra cálculos puros: lucro, ROI, margem, ágio, giro.
  Nada ali toca no banco, então os testes são rápidos e a regra tem uma única
  fonte de verdade.
- **`selectors.py`** monta métricas e séries para dashboard e vendas. Cards usam
  agregação no banco; séries pequenas são montadas em Python por portabilidade
  entre SQLite e Postgres.
- **`views.py`** orquestra formulários, filtros, permissões e respostas HTMX.

---

## 5. Modelo de dados

### `Category`

Categoria do usuário (Eletrodomésticos, PC, Automotivo...).

- `name`, `color` (8 opções mapeadas para a paleta), `created_at`
- única por usuário (`user`, `name`) — validação também no formulário, sem
  diferenciar maiúsculas/minúsculas
- ao apagar, os itens ficam **sem categoria** (`SET_NULL`)

### `Item`

Uma peça comprada para revenda.

- `name`, `condition` (`novo`, `usado`, `defeito`)
- `cost_cents` e `reference_cents` em **centavos**
- `acquired_on`, `status` (`estoque`, `vendido`, `arquivado`)
- `image` (upload em `media/items/`), `notes`
- índices por `(user, status)` e `(user, category)`

Propriedades derivadas: `sale`, `is_sold`, `profit_cents`, `roi`, `margin`,
`premium_vs_reference`, `discount_vs_reference`, `days_held`.

### `Sale`

Venda 1:1 com o item. Existe separada para permitir edição sem perder o
histórico e para manter a regra de negócio isolada.

- `price_cents`, `fees_cents`, `channel`, `sold_on`
- `clean()` impede valor zero e venda antes da aquisição
- `save()` marca o item como vendido
- `delete()` devolve o item ao estoque

### `UserPreference`

1:1 com o usuário, criada sob demanda por `UserPreference.for_user()`.

- `theme` (`claro`/`escuro`)
- `boxplot_mode` (`categoria`/`geral`/`ambos`)
- `stock_view` e `sales_view` (`lista`/`grade`)
- `chart_animations` (bool)

---

## 6. Funcionalidades em detalhe

### 6.1 Dashboard

- capital em estoque, lucro realizado, ROI médio, giro médio e ticket médio
- gráfico de **lucro por mês** (últimos 12 meses, meses vazios zerados)
- gráfico de **ROI por categoria**, ponderado pelo custo investido
- rankings de itens com maior lucro e itens recentes
- cada gráfico tem um botão **"i"** com explicação da métrica e da conta

### 6.2 Inventário

- busca por nome/observações
- filtros por status, categoria e **período de compra**
- ordenação por recentes, parados, nome, maior/menor custo
- alternância **lista/grade** (a preferência salva define o padrão)
- destaque de itens parados há mais de 14 dias
- ações: editar, arquivar/desarquivar, remover, vender
- aviso explícito ao remover item vendido: a venda sai do histórico e as
  métricas são recalculadas

### 6.3 Cadastro de item

- formulário em três colunas com upload quadrado à esquerda
- custo e referência aceitam `1.199,90`, `1199.90`, `R$ 1.199,90`
- validações: custo > 0, referência coerente com o custo, foto até 5 MB
- **categoria rápida** criada dentro do próprio formulário, via `fetch`,
  devolvendo JSON e inserindo a nova opção no select
- prévia "comprei X% abaixo do mercado" calculada no cliente

### 6.4 Venda

- modal `<dialog>` centralizado, aberto por HTMX
- valor, taxas, canal e data
- lucro, ROI, margem e ágio calculados **ao vivo** a cada digitação
- validações espelhadas no servidor: taxas não podem superar a venda, venda não
  pode ser anterior à compra

### 6.5 Edição de venda

Substituiu o antigo "desfazer venda" na interface:

- botões **Editar venda** no detalhe do item, na lista e na grade de vendas
- reutiliza o mesmo modal e o mesmo formulário, parametrizados por
  `acao`, `titulo_modal` e `rotulo_botao`
- recálculo imediato de lucro, ROI e margem
- retorno seguro para a página de origem via `next`, validado com
  `url_has_allowed_host_and_scheme` (sem open redirect)
- o endpoint `sale_delete` continua existindo e testado, mas não é oferecido
  na interface

### 6.6 Vendas

- busca por item, filtro por categoria e período
- visão em lista ou grade
- cards de receita, lucro, ROI, ticket médio e quantidade
- **rosca por categoria**, alternando entre receita e quantidade
- **boxplot de preços** por categoria, geral ou ambos (preferência)
- gráfico de ajuda contextual em cada visualização

### 6.7 Preferências (`/configuracoes/`)

- **switch sol/lua** para tema claro/escuro, com animação do knob e transição
  suave das cores
- modo do boxplot, visão padrão de estoque e vendas, animações dos gráficos
- o tema é aplicado no `<html data-theme="...">` **já no servidor**, via context
  processor, evitando flash de tema errado no primeiro paint
- respeita `prefers-reduced-motion`
- os gráficos se redesenham na troca de tema (`BriqueCharts.refreshTheme`)

### 6.8 Começar do zero

- seção própria em Configurações com confirmação por checkbox e diálogo
- apaga **itens, vendas e categorias** da conta
- mantém usuário, senha e preferências
- endpoint `POST /configuracoes/zerar/` exige `confirmo=sim`

### 6.9 Conta demo e cadastro

- login com toggle de senha e autofill corrigido
- conta demo com 15 itens e 5 vendas
- após a primeira conta real, o cadastro fecha automaticamente
- visitantes continuam podendo explorar a demo

---

## 7. Design system

### Paleta

| Token | Hex | Uso |
|---|---|---|
| `brand` | `#CE7F20` | ação, destaque, links |
| `sand` | `#EEDFC7` | superfícies, bordas, papel |
| `olive` | `#607938` | lucro, sucesso, estoque |
| `sand-900` (cacau) | `#533416` | tinta, sidebar, títulos |
| `clay` | `#963B22` | erro, prejuízo, ação destrutiva |

- títulos e números de destaque em **serifada do sistema** (sem download)
- botão primário em âmbar escuro
- terracota reservada para perigo e prejuízo

### Tema escuro

- implementado invertendo os tokens no fim de `theme/input.css`
- overrides sem `@layer` para vencer as camadas do Tailwind
- superfícies, sidebar, botões, overlays, autofill e setas de select têm
  tratamento próprio
- sidebar permanece em cacau profundo
- `base_auth.html` permanece claro de propósito (telas de entrada)

### Componentes

- card, botões (`primary`, `secondary`, `sm`), campos estilizados por
  `config/ui.py`, mensagens, estado vazio, modal `<dialog>`
- sidebar recolhível em trilho de ~72 px, estado persistido em
  `localStorage` (`bs-sidebar`)
- componente `.chart-help`: "i" discreto, `opacity-50`, aumenta no hover,
  abre um `<details>` com a explicação

---

## 8. Como o processo vem sendo conduzido

Esta seção registra o **jeito de trabalhar**, não só o resultado.

### Princípios

1. **Uma mudança de cada vez, com validação no fim.** Depois de cada bloco:
   testes, lint, `check`, migrations e `git diff --check`.
2. **Reproduzir antes de corrigir.** Os dois bugs mais recentes só foram
   fechados depois de identificar a causa raiz, não o sintoma.
3. **Teste de regressão para bug de interface.** Cada correção relevante ganhou
   um teste que falharia se o problema voltasse.
4. **Server-first.** Sempre que possível, a regra vive no servidor; o JavaScript
   só melhora a sensação de velocidade.
5. **Nada de dependência nova sem necessidade.** Tailwind standalone, Chart.js
   vendorizado, nenhum bundler.

### Linha do tempo

| Etapa | Entrega |
|---|---|
| Bootstrap | Django, settings, tooling, CI |
| Domínio | modelagem, dinheiro em centavos, cálculos e testes |
| Produto | autenticação, CRUD, fluxo de venda, dashboard |
| Interface | HTMX, parciais, dashboard renderizado no servidor |
| Qualidade | testes de agregação, isolamento e validação |
| Documentação | README, roadmap, licença, CI |
| Repaginação | paleta, sidebar recolhível, formulários, fotos |
| Preferências | tema, boxplot, visões, animações |
| Análises | rosca, boxplot, ajuda contextual, edição de venda, reset |

### O que aprendemos nos últimos bugs

**Bug 1 — "Adicionar ao inventário" não fazia nada.**

- *Sintoma:* clique no botão sem resposta visível.
- *Causa raiz:* o campo de nome da categoria rápida tinha `required` dentro de
  um painel escondido (`display: none`). O navegador tentava validar um campo
  invisível, não conseguia focá-lo e abortava o submit silenciosamente.
- *Correção:* remover `required` do painel rápido; a validação continua no JS,
  com mensagem amigável.
- *Prevenção:* teste que garante ausência de `required` nesse campo.

**Bug 2 — gráficos sumiam ao trocar lista por blocos.**

- *Sintoma:* ao alternar a visão de vendas, os canvases desapareciam.
- *Causa raiz:* os cards usavam a classe `reveal` (`opacity: 0` até o JS
  revelar). No swap `outerHTML` do HTMX, a revelação era aplicada ao elemento
  antigo; os novos cards ficavam invisíveis.
- *Correção:* remover `reveal` dos cards de gráfico e varrer o documento inteiro
  no `htmx:afterSettle`, em vez de confiar no alvo do evento.
- *Prevenção:* smoke test do partial em modo grade verificando canvases e dados.

**Bug 3 — nome do item chegava vazio no servidor.**

- *Causa raiz:* o painel de categoria rápida usava `name="name"` dentro do
  formulário do item; o navegador enviava dois valores e o Django lia o último.
- *Correção:* atributos `data-quick-name` / `data-quick-color`, sem `name`.
- *Prevenção:* teste que garante um único `name="name"` no formulário.

### Ritual de validação

```bash
./bin/tailwindcss -i theme/input.css -o static/css/app.css --minify
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
git diff --check
```

Quando não há navegador disponível no ambiente, a validação de interface é feita
com o cliente de testes do Django: renderização das rotas, presença dos
elementos-chave, respostas HTMX e regras de redirect.

---

## 9. Rotas principais

| Rota | Nome | Função |
|---|---|---|
| `/` | `dashboard` | painel e gráficos |
| `/entrar/` | `login` | login estilizado |
| `/cadastrar/` | `signup` | cadastro (fecha após a 1ª conta) |
| `/configuracoes/` | `preferences` | tema e preferências |
| `/configuracoes/zerar/` | `reset_data` | começar do zero |
| `/itens/` | `item_list` | inventário com filtros e visões |
| `/itens/novo/` | `item_create` | cadastro de item |
| `/itens/<pk>/` | `item_detail` | detalhe, métricas e ações |
| `/itens/<pk>/editar/` | `item_update` | edição do item |
| `/itens/<pk>/vender/` | `sale_create` | modal de venda |
| `/vendas/` | `sale_list` | histórico, gráficos e filtros |
| `/vendas/<pk>/editar/` | `sale_update` | edição de venda |
| `/categorias/` | `category_list` | gestão de categorias |
| `/categorias/criar-rapido/` | `category_quick_create` | categoria via JSON |
| `/health/` | `health` | healthcheck |

---

## 10. Segurança e isolamento

- todo queryset é filtrado por `request.user`; nenhuma confiança na URL
- acessar recurso de outro usuário retorna **404**
- testes cobrem listagem, detalhe, edição, venda e edição de venda alheia
- ações destrutivas exigem `POST` e `@require_POST`
- redirect de retorno validado contra open redirect
- em produção: cookies seguros, HSTS, `SECURE_SSL_REDIRECT` e
  `CSRF_TRUSTED_ORIGINS`
- upload de imagem limitado a 5 MB e servido por `MEDIA_ROOT`

---

## 11. Testes e qualidade

A suíte cobre, entre outros:

- conversão de BRL de ida e volta, incluindo entradas inválidas
- lucro, ROI, margem, ágio e giro — inclusive custo zero e prejuízo
- agregações do dashboard e séries dos gráficos
- boxplot: quartis, modos e valores extremos
- fluxo cadastro → venda → edição de venda
- upload de foto com persistência
- fechamento automático do cadastro
- isolamento entre usuários
- validações de formulário (taxas > venda, venda antes da compra)
- regressões dos bugs de interface descritos acima

```bash
make test    # pytest
make lint    # ruff
make check   # check + ruff + pytest
```

Estado atual: **87 testes passando**, ruff limpo, `check` sem problemas e
migrations em dia.

---

## 12. Rodando localmente

Com `make`:

```bash
make setup   # venv + dependências + migrations
make run     # migrations + servidor
```

Sem `make`:

```bash
./run.sh
```

Manual:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

Conta demo:

```text
usuário: demo
senha:   briquestats
```

Ao alterar templates ou classes:

```bash
make css     # compila minificado
make watch   # modo watch durante o desenvolvimento
```

---

## 13. Deploy (Railway)

1. Criar projeto no Railway e adicionar PostgreSQL.
2. Conectar o repositório.
3. Configurar `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`,
   `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL` e `SECURE_SSL_REDIRECT`.
4. O `railway.json` roda `collectstatic` no build e `migrate` no start.
5. Criar a conta demo com `python manage.py seed_demo`.

Atenção: `media/` local não é persistente em PaaS. Para produção com fotos, usar
volume persistente ou storage S3-compatível.

---

## 14. Dívidas técnicas e próximos passos

### Dívidas conhecidas

- `inventory/item_list.html` legado e não utilizado na raiz do app.
- Fotos ainda em filesystem local; produção exige storage persistente.
- Sem testes end-to-end de navegador; a validação de UI é feita via cliente de
  testes e inspeção de HTML.
- `sale_delete` permanece como endpoint sem entrada na interface; decide-se
  depois se vira ação administrativa ou é removido.
- Tema escuro cobre as telas principais, mas `base_auth.html` segue claro por
  escolha.

### Roadmap resumido

**v1.1 — usabilidade**

- [ ] fotos com thumbnail nos cards
- [ ] exportação CSV
- [ ] ordenação por lucro/ROI
- [ ] atalhos de teclado no modal

**v1.2 — inteligência**

- [ ] alerta de item parado
- [ ] comparação mês a mês
- [ ] projeção de capital preso
- [ ] preço mínimo para ROI alvo

**v2 — automação**

- [ ] importação de planilha
- [ ] integração Mercado Livre/OLX
- [ ] venda em lote
- [ ] despesas gerais
- [ ] multi-moeda

---

## 15. Leitura recomendada

- [`README.md`](README.md) — visão de produto, stack e deploy
- [`ROADMAP.md`](ROADMAP.md) — o que está fora do v1
- `inventory/services.py` — as regras financeiras
- `inventory/selectors.py` — como os números dos gráficos são montados
- `theme/input.css` — tokens, tema escuro e componentes
- `static/js/app.js` — modal, sidebar, switch de tema, categoria rápida
- `static/js/charts.js` — rosca e boxplot
