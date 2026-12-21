/* Header search: an entry point on a phone, and live suggestions while typing.
   With JavaScript off the field is a plain form that still submits to the catalogue. */
(function () {
  "use strict";

  var toggle = document.querySelector("[data-search-toggle]");
  var form = document.querySelector("[data-search-form]");
  if (form) {
    var input = form.querySelector("input[type=search]");
    var box = document.createElement("ul");
    box.className = "search-suggest";
    box.hidden = true;
    form.appendChild(box);
    var timer = null;
    var last = "";

    function close() { box.hidden = true; box.textContent = ""; }

    function render(items) {
      box.textContent = "";
      if (!items.length) { close(); return; }
      items.forEach(function (item) {
        var li = document.createElement("li");
        var a = document.createElement("a");
        a.href = item.url;
        a.textContent = item.title;
        li.appendChild(a);
        box.appendChild(li);
      });
      box.hidden = false;
    }

    if (input) {
      input.setAttribute("autocomplete", "off");
      input.addEventListener("input", function () {
        var term = input.value.trim();
        if (timer) window.clearTimeout(timer);
        if (term.length < 2) { close(); return; }
        timer = window.setTimeout(function () {
          if (term === last) return;
          last = term;
          fetch(form.action.replace(/\/courses.*$/, "/search/suggest") + "?q=" + encodeURIComponent(term), {
            headers: { "Accept": "application/json" }
          })
            .then(function (r) { return r.ok ? r.json() : { items: [] }; })
            .then(function (data) { render(data.items || []); })
            .catch(close);
        }, 180);
      });
      input.addEventListener("keydown", function (event) {
        if (event.key === "Escape") close();
      });
      document.addEventListener("click", function (event) {
        if (!form.contains(event.target)) close();
      });
    }
  }

  if (toggle && form) {
    toggle.addEventListener("click", function () {
      var open = form.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        var field = form.querySelector("input[type=search]");
        if (field) field.focus();
      }
    });
  }
})();
