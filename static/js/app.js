/* BriqueStats — comportamento de UI (sem framework) */

(function () {
  "use strict";

  var reduzirMovimento =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------------------------------------------------------------------
  // Modal (<dialog>) controlado pelo HTMX
  // ---------------------------------------------------------------------
  function modalEl() {
    return document.getElementById("modal");
  }

  document.addEventListener("DOMContentLoaded", function () {
    var modal = modalEl();
    if (modal) {
      modal.addEventListener("close", function () {
        modal.innerHTML = "";
      });
      // Clique no backdrop fecha
      modal.addEventListener("click", function (event) {
        if (event.target === modal) modal.close();
      });
    }

    document.querySelectorAll("[data-toast]").forEach(function (el) {
      window.setTimeout(function () {
        el.classList.add("opacity-0", "translate-y-2");
        window.setTimeout(function () {
          el.remove();
        }, 300);
      }, 5200);
    });

    setupMarketPreview();
    setupSidebar();
    setupPasswordToggles();
    setupPhotoField();
    setupQuickCategory();
    setupThemeSwitch();
    setupReveal(document);
  });

  document.body.addEventListener("htmx:afterSwap", function (event) {
    var modal = modalEl();
    if (!modal) return;
    var alvo = event.detail.target;
    if ((alvo === modal || modal.contains(alvo)) && modal.innerHTML.trim()) {
      if (!modal.open) modal.showModal();
    }
  });

  document.body.addEventListener("htmx:responseError", function () {
    var modal = modalEl();
    if (modal && !modal.open) modal.showModal();
  });

  document.body.addEventListener("htmx:afterSettle", function (event) {
    var alvo = event.detail && event.detail.target;
    if (!alvo) return;
    setupPhotoField(alvo);
    // O alvo pode ser o elemento antigo em swaps outerHTML; varrer o
    // documento garante que painéis recém-inseridos sejam revelados.
    setupReveal(document);
    setupMarketPreview(alvo);
  });

  // ---------------------------------------------------------------------
  // Sidebar recolhível (trilho de ícones), persistida no navegador
  // ---------------------------------------------------------------------
  function setupSidebar() {
    var botao = document.getElementById("sidebar-toggle");
    var sidebar = document.getElementById("app-sidebar");
    if (!botao || !sidebar) return;

    function aplicar(recolhida) {
      document.documentElement.dataset.sidebar = recolhida
        ? "collapsed"
        : "expanded";
      botao.setAttribute("aria-expanded", recolhida ? "false" : "true");
      botao.setAttribute(
        "title",
        recolhida ? "Expandir menu" : "Recolher menu"
      );
      botao.setAttribute(
        "aria-label",
        recolhida ? "Expandir menu lateral" : "Recolher menu lateral"
      );
    }

    aplicar(document.documentElement.dataset.sidebar === "collapsed");

    botao.addEventListener("click", function () {
      var recolher = document.documentElement.dataset.sidebar !== "collapsed";
      aplicar(recolher);
      try {
        localStorage.setItem("bs-sidebar", recolher ? "collapsed" : "expanded");
      } catch (erro) {
        /* modo privado pode bloquear o storage */
      }
    });
  }

  // ---------------------------------------------------------------------
  // Mostrar / ocultar senha
  // ---------------------------------------------------------------------
  function setupPasswordToggles() {
    document.querySelectorAll("[data-password-toggle]").forEach(function (botao) {
      if (botao.dataset.briqueBound === "1") return;
      botao.dataset.briqueBound = "1";

      botao.addEventListener("click", function () {
        var campo = botao.parentElement.querySelector("input");
        if (!campo) return;
        var oculto = campo.type === "password";
        campo.type = oculto ? "text" : "password";
        botao.setAttribute("aria-pressed", oculto ? "true" : "false");
        botao.setAttribute(
          "aria-label",
          oculto ? "Ocultar senha" : "Mostrar senha"
        );
        var olhoAberto = botao.querySelector("[data-eye-open]");
        var olhoFechado = botao.querySelector("[data-eye-off]");
        if (olhoAberto) olhoAberto.classList.toggle("hidden", oculto);
        if (olhoFechado) olhoFechado.classList.toggle("hidden", !oculto);
        campo.focus();
      });
    });
  }

  // ---------------------------------------------------------------------
  // Tema claro/escuro: switch com sol e lua, aplicado na hora
  // ---------------------------------------------------------------------
  function setupThemeSwitch() {
    var botao = document.getElementById("theme-switch");
    var raiz = document.documentElement;
    if (!botao || !raiz) return;

    var campo = document.querySelector("input[name='theme']");
    var legenda = document.querySelector("[data-theme-label]");
    var timer = null;

    function temaAtual() {
      return raiz.dataset.theme === "escuro" ? "escuro" : "claro";
    }

    function aplicar(tema, animar) {
      var animando = animar && !reduzirMovimento;
      if (animando) {
        raiz.classList.add("theme-changing");
        // Força o navegador a registrar as transições antes de trocar os tokens.
        raiz.getBoundingClientRect();
      }

      raiz.dataset.theme = tema;
      if (campo) campo.value = tema;
      botao.setAttribute(
        "aria-checked",
        tema === "escuro" ? "true" : "false"
      );
      if (legenda) legenda.textContent = tema === "escuro" ? "Escuro" : "Claro";

      if (animando) {
        if (timer) window.clearTimeout(timer);
        timer = window.setTimeout(function () {
          raiz.classList.remove("theme-changing");
        }, 520);
      }

      if (window.BriqueCharts && window.BriqueCharts.refreshTheme) {
        window.BriqueCharts.refreshTheme();
      }
    }

    aplicar(temaAtual(), false);

    if (botao.dataset.briqueBound === "1") return;
    botao.dataset.briqueBound = "1";
    botao.addEventListener("click", function () {
      aplicar(temaAtual() === "escuro" ? "claro" : "escuro", true);
    });
  }

  // ---------------------------------------------------------------------
  // Foto do item: prévia, arrastar-e-soltar e remoção
  // ---------------------------------------------------------------------
  function setupPhotoField(raiz) {
    var escopo = raiz && raiz.querySelectorAll ? raiz : document;
    escopo.querySelectorAll("[data-photo-field]").forEach(function (campo) {
      if (campo.dataset.briqueBound === "1") return;
      campo.dataset.briqueBound = "1";

      var drop = campo.querySelector("[data-photo-drop]");
      var input = campo.querySelector("input[type='file']");
      var preview = campo.querySelector("[data-photo-preview]");
      var placeholder = campo.querySelector("[data-photo-placeholder]");
      var hint = campo.querySelector("[data-photo-hint]");
      var limpar = campo.querySelector("input[name$='-clear']");
      if (!drop || !input) return;

      var urlAtual = null;

      function limparUrl() {
        if (urlAtual) {
          URL.revokeObjectURL(urlAtual);
          urlAtual = null;
        }
      }

      function mostrarArquivo(arquivo) {
        if (!arquivo || !arquivo.type || arquivo.type.indexOf("image/") !== 0) {
          return;
        }
        limparUrl();
        urlAtual = URL.createObjectURL(arquivo);
        if (preview) {
          preview.src = urlAtual;
          preview.classList.remove("hidden");
        }
        if (placeholder) placeholder.classList.add("hidden");
        if (hint) hint.textContent = "Trocar foto";
        if (limpar) limpar.checked = false;
      }

      input.addEventListener("change", function () {
        mostrarArquivo(input.files && input.files[0]);
      });

      ["dragenter", "dragover"].forEach(function (evento) {
        drop.addEventListener(evento, function (event) {
          event.preventDefault();
          drop.classList.add("is-dragover");
        });
      });

      ["dragleave", "dragend"].forEach(function (evento) {
        drop.addEventListener(evento, function () {
          drop.classList.remove("is-dragover");
        });
      });

      drop.addEventListener("drop", function (event) {
        event.preventDefault();
        drop.classList.remove("is-dragover");
        var arquivo = event.dataTransfer && event.dataTransfer.files[0];
        if (!arquivo) return;
        try {
          var transferencia = new DataTransfer();
          transferencia.items.add(arquivo);
          input.files = transferencia.files;
        } catch (erro) {
          /* navegador antigo: a prévia ainda funciona */
        }
        mostrarArquivo(arquivo);
      });

      if (limpar) {
        limpar.addEventListener("change", function () {
          if (limpar.checked) {
            limparUrl();
            if (preview) preview.classList.add("hidden");
            if (placeholder) placeholder.classList.remove("hidden");
            if (hint) hint.textContent = "Clique ou arraste";
          }
        });
      }
    });
  }

  // ---------------------------------------------------------------------
  // Categoria rápida dentro do formulário de item
  // ---------------------------------------------------------------------
  function setupQuickCategory() {
    var alternar = document.getElementById("quick-category-toggle");
    var painel = document.getElementById("quick-category");
    var formulario = document.getElementById("quick-category-form");
    if (!alternar || !painel || !formulario) return;

    var selectCategoria = document.querySelector("select[name='category']");
    var campoNome = formulario.querySelector("[data-quick-name]");
    var campoCor = formulario.querySelector("[data-quick-color]");
    var erro = document.getElementById("quick-category-error");
    var botao = document.getElementById("quick-category-submit");
    var token = document.querySelector(
      "#item-form input[name='csrfmiddlewaretoken']"
    );
    var enviando = false;

    function mostrarErro(mensagem) {
      if (!erro) return;
      erro.textContent = mensagem;
      erro.classList.remove("hidden");
    }

    alternar.addEventListener("click", function () {
      var aberto = !painel.classList.contains("hidden");
      painel.classList.toggle("hidden", aberto);
      alternar.setAttribute("aria-expanded", aberto ? "false" : "true");
      if (!aberto && campoNome) campoNome.focus();
    });

    function finalizar() {
      enviando = false;
      if (!botao) return;
      botao.disabled = false;
      botao.textContent = botao.dataset.rotulo || "Criar";
    }

    function criar() {
      if (enviando) return;
      if (!campoNome || !campoNome.value.trim()) {
        mostrarErro("Dê um nome à categoria.");
        if (campoNome) campoNome.focus();
        return;
      }
      if (erro) erro.classList.add("hidden");

      var dados = new FormData();
      dados.append("name", campoNome.value.trim());
      dados.append("color", campoCor ? campoCor.value : "azul");
      if (token) dados.append("csrfmiddlewaretoken", token.value);

      enviando = true;
      if (botao) {
        botao.disabled = true;
        botao.dataset.rotulo = botao.textContent;
        botao.textContent = "Criando...";
      }

      fetch(formulario.dataset.url, {
        method: "POST",
        body: dados,
        headers: token ? { "X-CSRFToken": token.value } : {},
        credentials: "same-origin",
      })
        .then(function (resposta) {
          return resposta.json().then(function (corpo) {
            return { ok: resposta.ok, corpo: corpo };
          });
        })
        .then(function (resultado) {
          if (!resultado.ok) {
            var mensagens = resultado.corpo && resultado.corpo.errors;
            var primeiro =
              mensagens &&
              Object.keys(mensagens).length &&
              mensagens[Object.keys(mensagens)[0]][0];
            mostrarErro(primeiro || "Não foi possível criar a categoria.");
            return;
          }
          var categoria = resultado.corpo;
          if (selectCategoria) {
            var opcao = new Option(
              categoria.name,
              String(categoria.id),
              true,
              true
            );
            selectCategoria.add(opcao);
            selectCategoria.value = String(categoria.id);
          }
          campoNome.value = "";
          painel.classList.add("hidden");
          alternar.setAttribute("aria-expanded", "false");
        })
        .catch(function () {
          mostrarErro("Falha de conexão. Tente novamente.");
        })
        .then(finalizar);
    }

    if (botao) botao.addEventListener("click", criar);

    if (campoNome) {
      campoNome.addEventListener("keydown", function (event) {
        if (event.key !== "Enter") return;
        event.preventDefault();
        criar();
      });
    }
  }

  // ---------------------------------------------------------------------
  // Revelação suave das seções ao rolar
  // ---------------------------------------------------------------------
  var observador = null;

  function setupReveal(raiz) {
    if (reduzirMovimento) return;
    var escopo = raiz && raiz.querySelectorAll ? raiz : document;
    var alvos = escopo.querySelectorAll(".reveal:not(.is-visible)");
    if (!alvos.length) return;

    if (!("IntersectionObserver" in window)) {
      alvos.forEach(function (el) {
        el.classList.add("is-visible");
      });
      return;
    }

    if (!observador) {
      observador = new IntersectionObserver(
        function (entradas) {
          entradas.forEach(function (entrada) {
            if (!entrada.isIntersecting) return;
            entrada.target.classList.add("is-visible");
            observador.unobserve(entrada.target);
          });
        },
        { rootMargin: "0px 0px -8% 0px", threshold: 0.08 }
      );
    }

    alvos.forEach(function (el) {
      observador.observe(el);
    });
  }

  // ---------------------------------------------------------------------
  // Formulário de item: prévia "comprei X% abaixo do mercado"
  // ---------------------------------------------------------------------
  function parseBRL(raw) {
    if (!raw) return null;
    var texto = String(raw)
      .replace(/R\$/g, "")
      .replace(/\s|\u00a0/g, "")
      .trim();
    if (!texto) return null;
    var temVirgula = texto.indexOf(",") !== -1;
    var temPonto = texto.indexOf(".") !== -1;

    if (temVirgula && temPonto) {
      texto = texto.replace(/\./g, "").replace(",", ".");
    } else if (temVirgula) {
      texto = texto.replace(",", ".");
    } else if (temPonto) {
      var partes = texto.split(".");
      if (partes.length === 2 && partes[1].length === 3 && partes[0].length <= 3) {
        texto = partes.join("");
      } else if (partes.length > 2) {
        texto = partes.join("");
      }
    }
    var numero = parseFloat(texto);
    if (!isFinite(numero)) return null;
    return Math.round(numero * 100);
  }

  function brl(cents) {
    return (cents / 100).toLocaleString("pt-BR", {
      style: "currency",
      currency: "BRL",
    });
  }

  function setupMarketPreview(raiz) {
    var form = document.getElementById("item-form");
    if (!form) return;
    if (form.dataset.previewBound === "1") return;
    if (raiz && raiz !== document && !raiz.contains(form)) return;
    form.dataset.previewBound = "1";

    var custo = form.querySelector("[name='cost_cents']");
    var referencia = form.querySelector("[name='reference_cents']");
    var saida = document.getElementById("market-preview");
    if (!custo || !referencia || !saida) return;

    function atualizar() {
      var c = parseBRL(custo.value);
      var r = parseBRL(referencia.value);
      if (!c || !r) {
        saida.innerHTML =
          '<span class="text-sand-600">Preencha custo e referência para ver a comparação.</span>';
        return;
      }
      var diff = ((r - c) / r) * 100;
      var sinal = diff >= 0 ? "abaixo" : "acima";
      var cor = diff >= 0 ? "text-olive-700" : "text-clay-600";
      var seta = diff >= 0 ? "↓" : "↑";
      saida.innerHTML =
        '<span class="' +
        cor +
        ' font-semibold tabular-nums">' +
        seta +
        " " +
        Math.abs(diff).toLocaleString("pt-BR", {
          minimumFractionDigits: 1,
          maximumFractionDigits: 1,
        }) +
        "%</span> " +
        '<span class="text-sand-700">' +
        sinal +
        " do preço de mercado</span>" +
        '<span class="mt-1 block text-xs text-sand-600">Economia de ' +
        brl(Math.max(r - c, 0)) +
        " em relação à referência.</span>";
    }

    custo.addEventListener("input", atualizar);
    referencia.addEventListener("input", atualizar);
    atualizar();
  }
})();
