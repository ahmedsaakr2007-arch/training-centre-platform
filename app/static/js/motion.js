/* Motion: everything here is additive. With JavaScript off the page is complete and
   readable; every effect is skipped when the visitor asks for reduced motion. */
(function () {
  "use strict";

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  var root = document.documentElement;
  root.classList.add("js");

  function on(fn) {
    if (reduce.matches) return;
    fn();
  }

  /* ---- staggered reveals as sections come into view ---- */
  function reveals() {
    var targets = document.querySelectorAll(
      ".section-head, .course-card, .steps li, .numbers-inner > div, .faq details, " +
      ".review-card, .footer-grid > *, .course-hero-media, .course-summary, .side-card"
    );
    if (!("IntersectionObserver" in window) || !targets.length) return;
    Array.prototype.forEach.call(targets, function (el) { el.classList.add("reveal"); });

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var el = entry.target;
        var siblings = el.parentNode ? Array.prototype.filter.call(el.parentNode.children, function (c) {
          return c.classList && c.classList.contains("reveal");
        }) : [];
        var index = Math.max(0, siblings.indexOf(el));
        el.style.transitionDelay = Math.min(index * 70, 350) + "ms";
        el.classList.add("is-in");
        io.unobserve(el);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });

    Array.prototype.forEach.call(targets, function (el) { io.observe(el); });

    // safety net: nothing may stay hidden if the observer never fires
    window.setTimeout(function () {
      Array.prototype.forEach.call(document.querySelectorAll(".reveal:not(.is-in)"), function (el) {
        el.classList.add("is-in");
      });
    }, 3000);
  }

  /* ---- the four numbers count up when the strip appears ---- */
  function counters() {
    var strip = document.querySelector(".numbers-inner");
    if (!strip || !("IntersectionObserver" in window)) return;
    var numbers = strip.querySelectorAll("strong");
    var done = false;

    function run() {
      Array.prototype.forEach.call(numbers, function (el) {
        var final = parseInt((el.textContent || "").replace(/[^\d]/g, ""), 10);
        if (!isFinite(final) || final <= 0) return;
        var start = null;
        var duration = 1100;
        var shown = 0;
        function step(ts) {
          if (start === null) start = ts;
          var p = Math.min(1, (ts - start) / duration);
          var eased = 1 - Math.pow(1 - p, 3);
          // only ever climbs towards the real number, never past it, never backwards
          var next = Math.min(final, Math.round(final * eased));
          if (next > shown) { shown = next; el.textContent = String(next); }
          if (p < 1) window.requestAnimationFrame(step);
          else el.textContent = String(final);
        }
        el.textContent = "0";
        window.requestAnimationFrame(step);
      });
    }

    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting || done) return;
        done = true;
        run();
        io.disconnect();
      });
    }, { threshold: 0.4 });
    io.observe(strip);
  }

  /* ---- slow scale and drift on the hero photo while scrolling ---- */
  function heroParallax() {
    var img = document.querySelector(".hero-visual img");
    if (!img) return;
    var ticking = false;
    function frame() {
      var rect = img.getBoundingClientRect();
      var progress = Math.min(1, Math.max(0, (window.innerHeight - rect.top) / (window.innerHeight + rect.height)));
      // never wider than resting size: the photo can only shrink, and only downward
      img.style.transform = "scale(" + (1 - progress * 0.03).toFixed(4) + ") translateY(" + Math.max(0, (progress - 0.5) * 12).toFixed(1) + "px)";
      ticking = false;
    }
    window.addEventListener("scroll", function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(frame);
    }, { passive: true });
    frame();
  }

  /* ---- FAQ opens with a real height animation instead of a jump ---- */
  function faq() {
    Array.prototype.forEach.call(document.querySelectorAll(".faq details"), function (details) {
      var summary = details.querySelector("summary");
      if (!summary || !details.animate) return;
      summary.addEventListener("click", function (event) {
        event.preventDefault();
        var body = details.querySelector("p");
        if (details.open) {
          var closing = details.animate(
            [{ height: details.offsetHeight + "px", opacity: 1 }, { height: summary.offsetHeight + "px", opacity: 0 }],
            { duration: 220, easing: "ease-out" }
          );
          closing.onfinish = function () { details.open = false; };
        } else {
          details.open = true;
          if (body) {
            details.animate(
              [{ height: summary.offsetHeight + "px", opacity: 0 }, { height: details.offsetHeight + "px", opacity: 1 }],
              { duration: 260, easing: "ease-out" }
            );
          }
        }
      });
    });
  }

  /* ---- drawer rows arrive one after another ---- */
  function drawer() {
    var nav = document.getElementById("site-nav");
    var toggle = document.querySelector("[data-nav-toggle]");
    if (!nav || !toggle) return;
    var rows = nav.querySelectorAll("a, .drawer-account, .drawer-signout");
    Array.prototype.forEach.call(rows, function (row, i) {
      row.style.setProperty("--row-delay", Math.min(i * 55, 320) + "ms");
    });
    nav.classList.add("has-stagger");
  }

  /* ---- anchors scroll smoothly, with the header taken into account ---- */
  function anchors() {
    var header = document.querySelector(".site-header");
    Array.prototype.forEach.call(document.querySelectorAll('a[href^="#"]'), function (link) {
      link.addEventListener("click", function (event) {
        var id = link.getAttribute("href");
        if (!id || id === "#") return;
        var target = document.querySelector(id);
        if (!target) return;
        event.preventDefault();
        var offset = header ? header.offsetHeight + 8 : 0;
        var top = target.getBoundingClientRect().top + window.pageYOffset - offset;
        window.scrollTo({ top: top, behavior: "smooth" });
        if (history.replaceState) history.replaceState(null, "", id);
      });
    });
  }

  function boot() {
    drawer();
    on(reveals);
    on(counters);
    on(heroParallax);
    on(faq);
    on(anchors);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  reduce.addEventListener && reduce.addEventListener("change", function () {
    if (reduce.matches) {
      Array.prototype.forEach.call(document.querySelectorAll(".reveal"), function (el) {
        el.classList.add("is-in");
        el.style.transitionDelay = "";
      });
    }
  });
})();
