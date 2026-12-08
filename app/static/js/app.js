/* =========================================================================
   Shared front-end behaviour (no framework, no CDN):
   1. mobile sidebar
   2. drag-and-drop upload zones with progress + filename feedback
   3. submit-state feedback (prevents double posting, shows processing)
   4. sortable tables
   5. client-side table search / row filtering
   6. clipboard helper for CSV snippets
   ========================================================================= */
(function () {
  "use strict";

  /* ---------------------------------------------------------------- 1 */
  function initSidebar() {
    var toggle = document.getElementById("navToggle");
    var sidebar = document.getElementById("sidebar");
    var scrim = document.getElementById("scrim");
    if (!toggle || !sidebar) return;

    function close() {
      sidebar.classList.remove("open");
      if (scrim) scrim.classList.remove("show");
      toggle.setAttribute("aria-expanded", "false");
    }
    function open() {
      sidebar.classList.add("open");
      if (scrim) scrim.classList.add("show");
      toggle.setAttribute("aria-expanded", "true");
    }
    toggle.addEventListener("click", function () {
      if (sidebar.classList.contains("open")) close(); else open();
    });
    if (scrim) scrim.addEventListener("click", close);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") close();
    });
    // Close the off-canvas nav after tapping a link (mobile only).
    sidebar.querySelectorAll(".nav a").forEach(function (link) {
      link.addEventListener("click", function () {
        if (window.innerWidth <= 960) close();
      });
    });
  }

  /* ---------------------------------------------------------------- 2 */
  function initDropzones() {
    document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
      var input = zone.querySelector('input[type="file"]');
      var label = zone.querySelector("[data-dz-file]");
      var form = zone.closest("form");
      if (!input) return;

      function showName() {
        if (!label) return;
        if (input.files && input.files.length) {
          var file = input.files[0];
          var size = file.size < 1024 * 1024
            ? (file.size / 1024).toFixed(1) + " KB"
            : (file.size / (1024 * 1024)).toFixed(2) + " MB";
          label.textContent = file.name + " \u00b7 " + size;
        } else {
          label.textContent = "";
        }
      }

      input.addEventListener("change", function () {
        showName();
        if (form && input.files && input.files.length) {
          var submit = form.querySelector('button[type="submit"]');
          if (submit) {
            submit.disabled = false;
            submit.classList.remove("is-disabled");
          }
        }
      });

      ["dragenter", "dragover"].forEach(function (name) {
        zone.addEventListener(name, function (event) {
          event.preventDefault();
          zone.classList.add("dragover");
        });
      });
      ["dragleave", "drop"].forEach(function (name) {
        zone.addEventListener(name, function (event) {
          event.preventDefault();
          zone.classList.remove("dragover");
        });
      });
      zone.addEventListener("drop", function (event) {
        if (!event.dataTransfer || !event.dataTransfer.files.length) return;
        input.files = event.dataTransfer.files;
        showName();
      });
    });
  }

  /* ---------------------------------------------------------------- 3 */
  function initSubmitFeedback() {
    document.querySelectorAll("form[data-processing]").forEach(function (form) {
      form.addEventListener("submit", function () {
        var bar = form.querySelector(".progress");
        var button = form.querySelector('button[type="submit"]');
        if (bar) bar.classList.add("show");
        if (button) {
          button.dataset.originalText = button.innerHTML;
          button.innerHTML = "Processing\u2026";
          // Keep the form enabled so the browser still sends the body, but
          // block an immediate second submission.
          setTimeout(function () { button.disabled = true; }, 10);
        }
      });
    });
  }

  /* ---------------------------------------------------------------- 4 */
  function cellValue(row, index) {
    var cell = row.children[index];
    if (!cell) return "";
    var raw = cell.getAttribute("data-sort-value");
    if (raw !== null) return raw;
    return cell.textContent.trim();
  }

  function compare(a, b) {
    var numA = parseFloat(String(a).replace(/[^0-9.\-]/g, ""));
    var numB = parseFloat(String(b).replace(/[^0-9.\-]/g, ""));
    var isNumA = a !== "" && !isNaN(numA);
    var isNumB = b !== "" && !isNaN(numB);
    if (isNumA && isNumB) return numA - numB;
    return String(a).localeCompare(String(b), undefined, { sensitivity: "base" });
  }

  function initSortableTables() {
    document.querySelectorAll("table[data-sortable]").forEach(function (table) {
      var body = table.tBodies[0];
      if (!body) return;
      Array.prototype.forEach.call(table.tHead ? table.tHead.rows[0].cells : [], function (th, index) {
        if (!th.classList.contains("sortable")) return;
        th.setAttribute("role", "button");
        th.setAttribute("tabindex", "0");
        th.setAttribute("aria-sort", "none");
        var arrow = document.createElement("span");
        arrow.className = "arrow";
        arrow.textContent = "\u2195";
        th.appendChild(arrow);

        function sort(direction) {
          var rows = Array.prototype.slice.call(body.rows);
          rows.sort(function (r1, r2) {
            var result = compare(cellValue(r1, index), cellValue(r2, index));
            return direction === "ascending" ? result : -result;
          });
          rows.forEach(function (row) { body.appendChild(row); });
          Array.prototype.forEach.call(table.tHead.rows[0].cells, function (other) {
            other.setAttribute("aria-sort", "none");
            var a = other.querySelector(".arrow");
            if (a) a.textContent = "\u2195";
          });
          th.setAttribute("aria-sort", direction);
          arrow.textContent = direction === "ascending" ? "\u2191" : "\u2193";
        }

        function toggle() {
          var current = th.getAttribute("aria-sort");
          sort(current === "ascending" ? "descending" : "ascending");
        }

        th.addEventListener("click", toggle);
        th.addEventListener("keydown", function (event) {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            toggle();
          }
        });
      });
    });
  }

  /* ---------------------------------------------------------------- 5 */
  function initTableSearch() {
    document.querySelectorAll("[data-table-filter]").forEach(function (input) {
      var table = document.querySelector(input.getAttribute("data-table-filter"));
      if (!table || !table.tBodies[0]) return;
      var counter = document.querySelector(input.getAttribute("data-count-target") || "");
      input.addEventListener("input", function () {
        var needle = input.value.toLowerCase().trim();
        var visible = 0;
        Array.prototype.forEach.call(table.tBodies[0].rows, function (row) {
          var match = !needle || row.textContent.toLowerCase().indexOf(needle) > -1;
          row.style.display = match ? "" : "none";
          if (match) visible += 1;
        });
        if (counter) counter.textContent = visible;
      });
    });
  }

  /* ---------------------------------------------------------------- 6 */
  function initCopyButtons() {
    document.querySelectorAll("[data-copy]").forEach(function (button) {
      button.addEventListener("click", function () {
        var text = button.getAttribute("data-copy");
        if (!text || !navigator.clipboard) return;
        navigator.clipboard.writeText(text).then(function () {
          var original = button.innerHTML;
          button.innerHTML = "Copied";
          setTimeout(function () { button.innerHTML = original; }, 1200);
        });
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSidebar();
    initDropzones();
    initSubmitFeedback();
    initSortableTables();
    initTableSearch();
    initCopyButtons();
  });
})();
