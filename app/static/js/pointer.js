/* Pointer-level motion: card tilt and light, hover pills, numbers, view transitions,
   back to top. Skipped entirely for a visitor who asks for reduced motion, and the
   site is complete without it. */
(function () {
  "use strict";

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  var fine = window.matchMedia("(hover: hover) and (pointer: fine)");
  if (reduce.matches) return;

  var root = document.documentElement;

  /* ---- course cards: subtle tilt plus a light that follows the pointer ---- */
  function cards() {
    if (!fine.matches) return;
    Array.prototype.forEach.call(document.querySelectorAll(".course-card"), function (card) {
      card.classList.add("has-pointer");
      var frame = null;
      function move(event) {
        if (frame) return;
        frame = window.requestAnimationFrame(function () {
          frame = null;
          var rect = card.getBoundingClientRect();
          var px = (event.clientX - rect.left) / rect.width;
          var py = (event.clientY - rect.top) / rect.height;
          var tiltX = (0.5 - py) * 3.2;
          var tiltY = (px - 0.5) * 3.2;
          card.style.setProperty("--tilt-x", tiltX.toFixed(2) + "deg");
          card.style.setProperty("--tilt-y", tiltY.toFixed(2) + "deg");
          card.style.setProperty("--light-x", (px * 100).toFixed(1) + "%");
          card.style.setProperty("--light-y", (py * 100).toFixed(1) + "%");
        });
      }
      card.addEventListener("pointermove", move);
      card.addEventListener("pointerleave", function () {
        card.style.removeProperty("--tilt-x");
        card.style.removeProperty("--tilt-y");
        card.style.removeProperty("--light-x");
        card.style.removeProperty("--light-y");
      });
    });
  }

  /* ---- the action pill is a real link, so it works without any of this ---- */
  function pills() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-card-action]"), function (pill) {
      var card = pill.closest(".course-card");
      if (!card) return;
      card.classList.add("has-pill");
      pill.addEventListener("click", function (event) {
        var href = pill.getAttribute("href");
        if (!href) return;
        if (!document.startViewTransition) return;
        event.preventDefault();
        document.startViewTransition(function () {
          window.location.href = href;
        });
      });
    });
  }

  /* ---- numbers: the one under the pointer lifts, the rest step back ---- */
  function numbers() {
    var strip = document.querySelector(".numbers-inner");
    if (!strip) return;
    var cells = strip.querySelectorAll(":scope > div");
    Array.prototype.forEach.call(cells, function (cell) {
      cell.addEventListener("pointerenter", function () {
        Array.prototype.forEach.call(cells, function (other) {
          other.classList.toggle("is-dim", other !== cell);
          other.classList.toggle("is-up", other === cell);
        });
      });
    });
    strip.addEventListener("pointerleave", function () {
      Array.prototype.forEach.call(cells, function (cell) {
        cell.classList.remove("is-dim", "is-up");
      });
    });
  }

  /* ---- section headers: a quiet chip appears on hover, only where it leads somewhere ---- */
  function chips() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-section-chip]"), function (head) {
      var target = head.getAttribute("data-section-chip");
      var label = head.getAttribute("data-section-chip-label") || "شوف الكل";
      if (!target) return;
      var chip = document.createElement("a");
      chip.className = "section-chip";
      chip.href = target;
      chip.textContent = label;
      head.appendChild(chip);
    });
  }

  /* ---- back to top ---- */
  function backToTop() {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "to-top";
    button.setAttribute("aria-label", "ارجع لأول الصفحة");
    button.innerHTML = "&#8593;";
    document.body.appendChild(button);
    var shown = false;
    window.addEventListener("scroll", function () {
      var should = window.pageYOffset > window.innerHeight * 0.9;
      if (should === shown) return;
      shown = should;
      button.classList.toggle("is-on", shown);
    }, { passive: true });
    button.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }

  /* ---- a real transition between pages where the browser supports it ---- */
  function transitions() {
    if (!document.startViewTransition) {
      root.classList.add("no-view-transition");
      return;
    }
    root.classList.add("has-view-transition");
    document.addEventListener("click", function (event) {
      var link = event.target.closest && event.target.closest("a[data-view-transition]");
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || link.target === "_blank") return;
      var url = new URL(link.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      event.preventDefault();
      document.startViewTransition(function () {
        window.location.href = url.href;
      });
    });
  }

  function boot() {
    cards();
    pills();
    numbers();
    chips();
    backToTop();
    transitions();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
