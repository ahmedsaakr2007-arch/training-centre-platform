/* Arabic validation messages, the same on every form. The browser's own bubbles are
   English, so we take over: novalidate on the form, our own text per field, one style. */
(function () {
  "use strict";

  var MESSAGES = {
    valueMissing: "املأ الحقل ده.",
    typeMismatch: "اكتب القيمة بشكل صحيح.",
    email: "اكتب بريد إلكتروني صحيح، زي name@example.com.",
    patternMismatch: "الصيغة مش مطابقة. راجع القيمة.",
    tooShort: "القيمة أقصر من اللازم.",
    tooLong: "القيمة أطول من اللازم.",
    rangeUnderflow: "القيمة أقل من المسموح.",
    rangeOverflow: "القيمة أكبر من المسموح.",
    badInput: "القيمة مش صحيحة.",
    checkbox: "لازم توافق قبل ما تكمّل."
  };

  function message(field) {
    var v = field.validity;
    var own = field.getAttribute("data-msg");
    if (own && (v.patternMismatch || v.typeMismatch || v.badInput)) return own;
    if (v.valueMissing) return field.type === "checkbox" ? MESSAGES.checkbox : MESSAGES.valueMissing;
    if (v.typeMismatch && field.type === "email") return MESSAGES.email;
    if (v.typeMismatch) return MESSAGES.typeMismatch;
    if (v.patternMismatch) return MESSAGES.patternMismatch;
    if (v.tooShort) return MESSAGES.tooShort;
    if (v.tooLong) return MESSAGES.tooLong;
    if (v.rangeUnderflow) return MESSAGES.rangeUnderflow;
    if (v.rangeOverflow) return MESSAGES.rangeOverflow;
    if (v.badInput) return MESSAGES.badInput;
    return "";
  }

  function errorFor(field) {
    var id = field.id || field.name;
    var holder = document.getElementById("err-" + id);
    if (!holder) {
      holder = document.createElement("p");
      holder.className = "form-error";
      holder.id = "err-" + id;
      field.insertAdjacentElement("afterend", holder);
    }
    return holder;
  }

  function check(field) {
    if (!field.willValidate) return true;
    var text = field.checkValidity() ? "" : message(field);
    var holder = errorFor(field);
    holder.textContent = text;
    holder.hidden = !text;
    field.setAttribute("aria-invalid", text ? "true" : "false");
    if (text) field.classList.add("is-invalid");
    else field.classList.remove("is-invalid");
    return !text;
  }

  Array.prototype.forEach.call(document.querySelectorAll("form"), function (form) {
    if (form.hasAttribute("data-no-validate")) return;
    form.setAttribute("novalidate", "novalidate");
    var fields = Array.prototype.filter.call(form.elements, function (el) {
      return el.willValidate && el.type !== "hidden" && el.type !== "submit";
    });
    fields.forEach(function (field) {
      field.addEventListener("blur", function () { if (field.value !== "" || field.required) check(field); });
      field.addEventListener("input", function () {
        if (field.getAttribute("aria-invalid") === "true") check(field);
      });
    });
    form.addEventListener("submit", function (event) {
      var first = null;
      fields.forEach(function (field) {
        if (!check(field) && !first) first = field;
      });
      if (first) {
        event.preventDefault();
        first.focus();
      }
    });
  });
})();
