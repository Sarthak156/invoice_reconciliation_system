/* =========================================================================
   Dashboard charts.
   Data is injected by the server as JSON built from the current run only
   (never hard-coded). Chart.js is bundled locally so the app works offline.
   ========================================================================= */
(function () {
  "use strict";

  var COLORS = {
    paid: "#12805c",
    partial: "#a15c07",
    unpaid: "#b42318",
    overpaid: "#5b21b6",
    review: "#b4460a",
    teal: "#12b3a6",
    blue: "#3b82f6",
    navy: "#163451",
    line: "#e3e9f0",
    ink: "#334155",
    inkMuted: "#64748b",
    gray: "#94a3b8"
  };
  var STATUS_COLORS = [COLORS.paid, COLORS.partial, COLORS.unpaid, COLORS.overpaid, COLORS.review];

  function moneyTick(value) {
    var n = Number(value) || 0;
    if (Math.abs(n) >= 10000000) return (n / 10000000).toFixed(1) + "Cr";
    if (Math.abs(n) >= 100000) return (n / 100000).toFixed(1) + "L";
    if (Math.abs(n) >= 1000) return (n / 1000).toFixed(1) + "k";
    return String(n);
  }

  function unavailable(canvasId, message) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;
    var note = document.createElement("div");
    note.className = "empty";
    note.style.padding = "22px";
    note.innerHTML = "<p class='small mb-0'>" + message + "</p>";
    canvas.parentNode.replaceChild(note, canvas);
  }

  function readData() {
    var node = document.getElementById("chart-data");
    if (!node) return null;
    try {
      return JSON.parse(node.textContent);
    } catch (error) {
      return null;
    }
  }

  function baseOptions(extra) {
    var options = {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 420 },
      plugins: {
        legend: {
          position: "bottom",
          labels: { boxWidth: 11, boxHeight: 11, usePointStyle: true, pointStyle: "circle",
                    color: COLORS.ink, font: { size: 11 } }
        },
        tooltip: {
          backgroundColor: "#0f2540",
          padding: 10,
          cornerRadius: 8,
          titleFont: { size: 12 },
          bodyFont: { size: 12 }
        }
      }
    };
    return Object.assign(options, extra || {});
  }

  function build() {
    if (typeof Chart === "undefined") {
      ["chartStatus", "chartValues", "chartMatch", "chartSplit", "chartExceptions", "chartVendor"]
        .forEach(function (id) {
          unavailable(id, "Charts could not be loaded because the bundled Chart.js file is missing.");
        });
      return;
    }
    var data = readData();
    if (!data) return;

    Chart.defaults.font.family =
      '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';
    Chart.defaults.color = COLORS.inkMuted;

    /* 1. Invoice status distribution ---------------------------------- */
    var statusEl = document.getElementById("chartStatus");
    if (statusEl) {
      new Chart(statusEl, {
        type: "doughnut",
        data: {
          labels: data.status_distribution.labels,
          datasets: [{
            data: data.status_distribution.values,
            backgroundColor: STATUS_COLORS,
            borderColor: "#fff",
            borderWidth: 2,
            hoverOffset: 6
          }]
        },
        options: baseOptions({
          cutout: "58%",
          plugins: Object.assign({}, baseOptions().plugins, {
            legend: {
              position: "right",
              labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "circle",
                        color: COLORS.ink, font: { size: 11 } }
            },
            tooltip: {
              backgroundColor: "#0f2540",
              callbacks: {
                label: function (ctx) {
                  var total = ctx.dataset.data.reduce(function (a, b) { return a + b; }, 0);
                  var pct = total ? Math.round((ctx.parsed / total) * 100) : 0;
                  return " " + ctx.label + ": " + ctx.parsed + " (" + pct + "%)";
                }
              }
            }
          })
        })
      });
    }

    /* 2. Invoice value vs allocated payments by status ----------------- */
    var valuesEl = document.getElementById("chartValues");
    if (valuesEl) {
      new Chart(valuesEl, {
        type: "bar",
        data: {
          labels: data.value_by_status.labels,
          datasets: [
            {
              label: "Invoice value",
              data: data.value_by_status.invoice_values,
              backgroundColor: COLORS.navy,
              borderRadius: 4,
              maxBarThickness: 26
            },
            {
              label: "Allocated payments",
              data: data.value_by_status.paid_values,
              backgroundColor: COLORS.teal,
              borderRadius: 4,
              maxBarThickness: 26
            }
          ]
        },
        options: baseOptions({
          scales: {
            y: { beginAtZero: true, ticks: { callback: moneyTick }, grid: { color: COLORS.line } },
            x: { grid: { display: false } }
          }
        })
      });
    }

    /* 3. Matched vs unmatched payments --------------------------------- */
    var matchEl = document.getElementById("chartMatch");
    if (matchEl) {
      new Chart(matchEl, {
        type: "bar",
        data: {
          labels: data.matched_vs_unmatched.labels,
          datasets: [{
            label: "Payment rows",
            data: data.matched_vs_unmatched.values,
            backgroundColor: [COLORS.paid, COLORS.unpaid, COLORS.partial, COLORS.review, COLORS.gray],
            borderRadius: 4,
            maxBarThickness: 22
          }]
        },
        options: baseOptions({
          indexAxis: "y",
          plugins: Object.assign({}, baseOptions().plugins, { legend: { display: false } }),
          scales: {
            x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: COLORS.line } },
            y: { grid: { display: false } }
          }
        })
      });
    }

    /* 4. Eligible vs held payment value -------------------------------- */
    var splitEl = document.getElementById("chartSplit");
    if (splitEl) {
      new Chart(splitEl, {
        type: "doughnut",
        data: {
          labels: data.payment_value_split.labels,
          datasets: [{
            data: data.payment_value_split.values,
            backgroundColor: [COLORS.teal, COLORS.unpaid],
            borderColor: "#fff",
            borderWidth: 2,
            hoverOffset: 6
          }]
        },
        options: baseOptions({
          cutout: "58%",
          plugins: Object.assign({}, baseOptions().plugins, {
            tooltip: {
              backgroundColor: "#0f2540",
              callbacks: {
                label: function (ctx) {
                  return " " + ctx.label + ": " + Number(ctx.parsed).toLocaleString();
                }
              }
            }
          })
        })
      });
    }

    /* 5. Exceptions by category ---------------------------------------- */
    var exceptionEl = document.getElementById("chartExceptions");
    if (exceptionEl) {
      if (!data.exception_categories.labels.length) {
        unavailable("chartExceptions", "No exceptions were recorded in this run - nothing to chart.");
      } else {
        new Chart(exceptionEl, {
          type: "bar",
          data: {
            labels: data.exception_categories.labels,
            datasets: [{
              label: "Occurrences",
              data: data.exception_categories.values,
              backgroundColor: COLORS.review,
              borderRadius: 4,
              maxBarThickness: 20
            }]
          },
          options: baseOptions({
            indexAxis: "y",
            plugins: Object.assign({}, baseOptions().plugins, { legend: { display: false } }),
            scales: {
              x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: COLORS.line } },
              y: { grid: { display: false }, ticks: { font: { size: 10 } } }
            }
          })
        });
      }
    }

    /* 6. Outstanding by vendor ------------------------------------------ */
    var vendorEl = document.getElementById("chartVendor");
    if (vendorEl) {
      if (!data.vendor_outstanding || !data.vendor_outstanding.available) {
        unavailable("chartVendor",
          "No outstanding amount per vendor: either the invoice file has no vendor column mapped, or every matched invoice is settled.");
      } else {
        new Chart(vendorEl, {
          type: "bar",
          data: {
            labels: data.vendor_outstanding.labels,
            datasets: [{
              label: "Outstanding",
              data: data.vendor_outstanding.values,
              backgroundColor: COLORS.navy,
              borderRadius: 4,
              maxBarThickness: 22
            }]
          },
          options: baseOptions({
            indexAxis: "y",
            plugins: Object.assign({}, baseOptions().plugins, { legend: { display: false } }),
            scales: {
              x: { beginAtZero: true, ticks: { callback: moneyTick }, grid: { color: COLORS.line } },
              y: { grid: { display: false }, ticks: { font: { size: 10 } } }
            }
          })
        });
      }
    }
  }

  document.addEventListener("DOMContentLoaded", build);
})();
