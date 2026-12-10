/* BriqueStats — gráficos de vendas (Chart.js) */

(function () {
  "use strict";

  if (typeof Chart === "undefined") return;

  var charts = {};

  Chart.defaults.font.family =
    'Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';

  function temaEscuro() {
    return document.documentElement.dataset.theme === "escuro";
  }

  function corTexto() {
    return temaEscuro() ? "#d8c4a5" : "#74573a";
  }

  function corGrade() {
    return temaEscuro()
      ? "rgba(74, 54, 36, 0.65)"
      : "rgba(224, 203, 169, 0.5)";
  }

  function clarear(hex, fator) {
    var valor = String(hex || "#b08f63").replace("#", "");
    if (valor.length === 3) {
      valor = valor
        .split("")
        .map(function (c) {
          return c + c;
        })
        .join("");
    }
    var numero = parseInt(valor, 16);
    var r = (numero >> 16) & 255;
    var g = (numero >> 8) & 255;
    var b = numero & 255;
    var alvo = 251;
    function misturar(canal) {
      return Math.round(canal + (alvo - canal) * fator);
    }
    return (
      "#" +
      [misturar(r), misturar(g), misturar(b)]
        .map(function (canal) {
          return canal.toString(16).padStart(2, "0");
        })
        .join("")
    );
  }

  function corCategoria(hex) {
    return temaEscuro() ? clarear(hex, 0.45) : hex;
  }

  var brl = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

  function money(valor) {
    return brl.format(Number(valor) || 0);
  }

  function hexToRgba(hex, alpha) {
    var valor = String(hex || "#b08f63").replace("#", "");
    if (valor.length === 3) {
      valor = valor
        .split("")
        .map(function (c) {
          return c + c;
        })
        .join("");
    }
    var numero = parseInt(valor, 16);
    var r = (numero >> 16) & 255;
    var g = (numero >> 8) & 255;
    var b = numero & 255;
    return "rgba(" + r + "," + g + "," + b + "," + alpha + ")";
  }

  // -----------------------------------------------------------------------
  // Plugin de boxplot horizontal desenhado sobre um gráfico de barras
  // transparente (uma "categoria" por linha).
  // -----------------------------------------------------------------------
  function criarPluginBoxplot(boxes) {
    return {
      id: "briqueBoxplot",
      afterDatasetsDraw: function (chart) {
        var meta = chart.getDatasetMeta(0);
        var eixoX = chart.scales.x;
        var eixoY = chart.scales.y;
        if (!boxes.length || !meta || !eixoX || !eixoY) return;

        var ctx = chart.ctx;
        var banda = eixoY.getBandWidth ? eixoY.getBandWidth() : 24;
        var altura = Math.min(banda * 0.5, 28);

        ctx.save();
        boxes.forEach(function (box, indice) {
          var elemento = meta.data[indice];
          if (!elemento) return;

          var centro = elemento.y;
          var xMin = eixoX.getPixelForValue(box.min);
          var xQ1 = eixoX.getPixelForValue(box.q1);
          var xMediana = eixoX.getPixelForValue(box.median);
          var xQ3 = eixoX.getPixelForValue(box.q3);
          var xMax = eixoX.getPixelForValue(box.max);
          var cor = corCategoria(box.color || "#b08f63");

          // bigodes
          ctx.strokeStyle = hexToRgba(cor, 0.8);
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.moveTo(xMin, centro);
          ctx.lineTo(xMax, centro);
          ctx.stroke();

          var tampa = altura * 0.42;
          ctx.beginPath();
          ctx.moveTo(xMin, centro - tampa);
          ctx.lineTo(xMin, centro + tampa);
          ctx.moveTo(xMax, centro - tampa);
          ctx.lineTo(xMax, centro + tampa);
          ctx.stroke();

          // caixa Q1–Q3
          var largura = Math.max(xQ3 - xQ1, 2);
          ctx.fillStyle = hexToRgba(cor, 0.35);
          ctx.strokeStyle = cor;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.roundRect(
            xQ1,
            centro - altura / 2,
            largura,
            altura,
            Math.min(4, altura / 3)
          );
          ctx.fill();
          ctx.stroke();

          // mediana
          ctx.strokeStyle = cor;
          ctx.lineWidth = 2.5;
          ctx.beginPath();
          ctx.moveTo(xMediana, centro - altura / 2);
          ctx.lineTo(xMediana, centro + altura / 2);
          ctx.stroke();
        });
        ctx.restore();
      },
    };
  }

  // -----------------------------------------------------------------------
  // Inicialização
  // -----------------------------------------------------------------------
  function lerDados() {
    var script = document.getElementById("sales-chart-data");
    if (!script) return null;
    try {
      return JSON.parse(script.textContent);
    } catch (erro) {
      return null;
    }
  }

  function destruirTudo() {
    Object.keys(charts).forEach(function (id) {
      if (charts[id]) charts[id].destroy();
      delete charts[id];
    });
  }

  function animacao(ativo) {
    return ativo
      ? { duration: 700, easing: "easeOutQuart" }
      : false;
  }

  function criarRosca(dados) {
    var canvas = document.getElementById("chart-sales-categories");
    if (!canvas) return null;

    var categorias = dados.categories || {};
    var chart = new Chart(canvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: categorias.labels || [],
        datasets: [
          {
            data: categorias.revenue || [],
            backgroundColor: (categorias.colors || []).map(corCategoria),
            borderColor: temaEscuro() ? "#241a10" : "#ffffff",
            borderWidth: 2,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: animacao(dados.animate !== false),
        cutout: "58%",
        plugins: {
          legend: {
            position: "bottom",
            labels: {
              boxWidth: 10,
              boxHeight: 10,
              usePointStyle: true,
              pointStyle: "circle",
              padding: 14,
              font: { size: 11 },
            },
          },
          tooltip: {
            callbacks: {
              label: function (contexto) {
                var total = contexto.dataset.data.reduce(function (soma, valor) {
                  return soma + Number(valor || 0);
                }, 0);
                var valor = Number(contexto.raw || 0);
                var fatia = total ? (valor / total) * 100 : 0;
                var formatado =
                  chart.$briqueMetric === "count"
                    ? valor + (valor === 1 ? " venda" : " vendas")
                    : money(valor);
                return (
                  " " +
                  formatado +
                  " · " +
                  fatia.toLocaleString("pt-BR", {
                    maximumFractionDigits: 1,
                  }) +
                  "%"
                );
              },
            },
          },
        },
      },
    });

    chart.$briqueMetric = "revenue";
    configurarAbasRosca(chart, categorias);
    return chart;
  }

  function configurarAbasRosca(chart, categorias) {
    var abas = document.querySelectorAll("[data-pie-metric]");
    abas.forEach(function (aba) {
      if (aba.dataset.briqueBound === "1") return;
      aba.dataset.briqueBound = "1";
      aba.addEventListener("click", function () {
        var metrica = aba.dataset.pieMetric === "count" ? "count" : "revenue";
        chart.$briqueMetric = metrica;
        chart.data.datasets[0].data = categorias[metrica] || [];
        abas.forEach(function (outra) {
          outra.setAttribute(
            "aria-pressed",
            outra === aba ? "true" : "false"
          );
          outra.classList.toggle("pie-tab-active", outra === aba);
        });
        chart.update();
      });
    });
  }

  function criarBoxplot(dados) {
    var canvas = document.getElementById("chart-sales-boxplot");
    if (!canvas) return null;

    var caixas = dados.boxes || [];
    var maiorPreco = caixas.reduce(function (maior, caixa) {
      return Math.max(maior, Number(caixa.max) || 0);
    }, 1);
    var chart = new Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: caixas.map(function (caixa) {
          return caixa.label;
        }),
        datasets: [
          {
            data: caixas.map(function (caixa) {
              return caixa.median;
            }),
            backgroundColor: "rgba(0,0,0,0)",
            borderWidth: 0,
            barPercentage: 0.6,
            categoryPercentage: 0.8,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        animation: animacao(dados.animate !== false),
        layout: { padding: { left: 4, right: 8 } },
        scales: {
          x: {
            beginAtZero: true,
            suggestedMax: maiorPreco * 1.05,
            grid: { color: corGrade() },
            border: { display: false },
            ticks: {
              maxTicksLimit: 5,
              font: { size: 10 },
              callback: function (valor) {
                return "R$ " + Number(valor).toLocaleString("pt-BR");
              },
            },
          },
          y: {
            grid: { display: false },
            border: { display: false },
            ticks: { font: { size: 11 } },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            intersect: false,
            callbacks: {
              title: function (itens) {
                var indice = itens[0].dataIndex;
                var caixa = caixas[indice];
                if (!caixa) return "";
                return (
                  caixa.label +
                  " · " +
                  caixa.count +
                  (caixa.count === 1 ? " venda" : " vendas")
                );
              },
              label: function (contexto) {
                var caixa = caixas[contexto.dataIndex];
                if (!caixa) return "";
                return [
                  "Mínimo: " + money(caixa.min),
                  "Q1: " + money(caixa.q1),
                  "Mediana: " + money(caixa.median),
                  "Q3: " + money(caixa.q3),
                  "Máximo: " + money(caixa.max),
                ];
              },
            },
          },
        },
      },
      plugins: [criarPluginBoxplot(caixas)],
    });

    return chart;
  }

  function init() {
    Chart.defaults.color = corTexto();
    var dados = lerDados();
    destruirTudo();
    if (!dados) return;

    var rosca = criarRosca(dados);
    if (rosca) charts["sales-categories"] = rosca;

    var boxplot = criarBoxplot(dados);
    if (boxplot) charts["sales-boxplot"] = boxplot;
  }

  function refreshTheme() {
    init();
  }

  window.BriqueCharts = { init: init, refreshTheme: refreshTheme };

  document.addEventListener("DOMContentLoaded", init);
  document.body.addEventListener("htmx:afterSettle", function (evento) {
    var alvo = evento.detail && evento.detail.target;
    if (!alvo) return;
    if (
      alvo.id === "sales-panel" ||
      (alvo.querySelector && alvo.querySelector("#sales-chart-data"))
    ) {
      init();
    }
  });
})();
