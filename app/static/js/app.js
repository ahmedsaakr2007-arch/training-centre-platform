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
    guardForms();
    closeMenuOnResize();
  });
})();
