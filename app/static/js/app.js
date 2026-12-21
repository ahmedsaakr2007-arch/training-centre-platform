/* Small progressive enhancements: menu toggle, double-submit guard, note counter. */
(function () {
  "use strict";

  function setupNav() {
    var toggles = document.querySelectorAll("[data-nav-toggle]");
    Array.prototype.forEach.call(toggles, function (button) {
      var targetId = button.getAttribute("aria-controls");
      var target = targetId ? document.getElementById(targetId) : null;
      if (!target) return;
      button.addEventListener("click", function () {
        var open = target.classList.toggle("is-open");
        button.setAttribute("aria-expanded", open ? "true" : "false");
      });
    });
  }


  function setupHeader() {
    var header = document.querySelector(".site-header");
    if (!header) return;
    var last = window.pageYOffset;
    var hidden = false;
    window.addEventListener("scroll", function () {
      var y = window.pageYOffset;
      var goingDown = y > last && y > 120;
      if (goingDown !== hidden) {
        hidden = goingDown;
        header.classList.toggle("is-hidden", hidden);
      }
      last = y;
    }, { passive: true });
  }

  function setupOverflow() {
    var button = document.querySelector("[data-overflow-toggle]");
    var panel = document.getElementById("overflow-panel");
    if (!button || !panel) return;
    button.addEventListener("click", function (event) {
      event.stopPropagation();
      var open = panel.classList.toggle("is-open");
      button.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("click", function () {
      panel.classList.remove("is-open");
      button.setAttribute("aria-expanded", "false");
    });
  }

  function setupDrawer() {
    var nav = document.getElementById("site-nav");
    var scrim = document.querySelector("[data-nav-scrim]");
    var closers = document.querySelectorAll("[data-nav-close], [data-nav-scrim]");
    if (!nav) return;
    Array.prototype.forEach.call(closers, function (el) {
      el.addEventListener("click", function () {
        nav.classList.remove("is-open");
        if (scrim) scrim.classList.remove("is-open");
      });
    });
    var toggle = document.querySelector("[data-nav-toggle]");
    if (toggle) {
      toggle.addEventListener("click", function () {
        window.setTimeout(function () {
          if (scrim) scrim.classList.toggle("is-open", nav.classList.contains("is-open"));
        }, 0);
      });
    }
  }

  function guardForms() {
    Array.prototype.forEach.call(document.querySelectorAll("form"), function (form) {
      form.addEventListener("submit", function () {
        var buttons = form.querySelectorAll("button[type=submit]");
        window.setTimeout(function () {
          Array.prototype.forEach.call(buttons, function (button) {
            button.disabled = true;
          });
        }, 30);
      });
    });
  }

  function closeMenuOnResize() {
    window.addEventListener("resize", function () {
      if (window.innerWidth >= 900) {
        var nav = document.getElementById("site-nav");
        if (nav) nav.classList.remove("is-open");
      }
      if (window.innerWidth >= 1024) {
        var side = document.getElementById("admin-side");
        if (side) side.classList.remove("is-open");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    setupNav();
  setupHeader();
  setupOverflow();
  setupDrawer();
    guardForms();
    closeMenuOnResize();
  });
})();
