(function () {
  "use strict";

  var script = document.currentScript;
  if (!script) { return; }

  var slug = script.getAttribute("data-shop");
  if (!slug) {
    console.warn("[SalesAssistant] صفت data-shop روی اسکریپت تنظیم نشده است.");
    return;
  }

  var base = script.getAttribute("data-base");
  if (!base) {
    try {
      base = new URL(script.src, window.location.href).origin;
    } catch (e) {
      base = "";
    }
  }

  function normalizeColor(value) {
    if (typeof value !== "string") { return null; }
    var candidate = value.trim();
    return /^#[0-9a-fA-F]{6}$/.test(candidate) ? candidate.toLowerCase() : null;
  }

  // Optional per-install overrides: data-color="#1f4e5a" data-position="left|right".
  var overrideColor = normalizeColor(script.getAttribute("data-color"));
  var overridePosition = script.getAttribute("data-position");
  if (overridePosition !== "left" && overridePosition !== "right") { overridePosition = null; }

  var state = {
    open: false,
    color: "#c05a2e",
    position: overridePosition || "right",
    frameCreated: false,
    frameUrl: base + "/embed/" + encodeURIComponent(slug),
    configUrl: base + "/api/widget/" + encodeURIComponent(slug) + "/config"
  };

  var host = document.createElement("div");
  host.setAttribute("dir", "rtl");
  host.style.cssText =
    "position:fixed;bottom:calc(20px + env(safe-area-inset-bottom, 0px));right:20px;" +
    "z-index:2147483000;width:0;height:0;direction:rtl;" +
    "font-family:system-ui,'Segoe UI',Tahoma,sans-serif;";
  host.style.setProperty("--sa-color", state.color);

  var shadow = host.attachShadow({ mode: "open" });
  shadow.innerHTML =
    "<style>" +
    "*,*::before,*::after{box-sizing:border-box;}" +
    "button{font:inherit;margin:0;}" +
    ".sa-launcher{position:absolute;bottom:0;right:0;width:62px;height:62px;padding:0;" +
    "display:flex;align-items:center;justify-content:center;cursor:pointer;color:#fff;" +
    "border:2px solid rgba(255,255,255,.9);border-radius:50% 50% 8px 50%;" +
    "background:var(--sa-color);" +
    "background:linear-gradient(145deg,color-mix(in srgb,var(--sa-color) 82%,#fff),var(--sa-color));" +
    "box-shadow:0 12px 30px color-mix(in srgb,var(--sa-color) 42%,transparent),0 3px 8px rgba(0,0,0,.14);" +
    "transition:transform .18s ease,box-shadow .18s ease;}" +
    ".sa-launcher:hover{transform:translateY(-2px) scale(1.04);}" +
    ".sa-launcher:active{transform:scale(.96);}" +
    ".sa-launcher:focus-visible{outline:3px solid color-mix(in srgb,var(--sa-color) 45%,#fff);outline-offset:3px;}" +
    ".sa-icon{display:flex;align-items:center;justify-content:center;}" +
    ".sa-icon-chevron{display:none;}" +
    ":host(.is-open) .sa-icon-sparkle{display:none;}" +
    ":host(.is-open) .sa-icon-chevron{display:flex;}" +
    ".sa-panel{position:absolute;bottom:78px;right:0;width:min(400px,calc(100vw - 24px));" +
    "height:min(660px,calc(100vh - 110px));height:min(660px,calc(100dvh - 110px));" +
    "background:#fdf8f3;border-radius:24px;overflow:hidden;border:1px solid rgba(31,42,42,.08);" +
    "box-shadow:0 26px 70px rgba(31,42,42,.26),0 6px 20px rgba(31,42,42,.10);" +
    "opacity:0;visibility:hidden;pointer-events:none;transform:translateY(12px) scale(.97);" +
    "transform-origin:bottom right;transition:opacity .2s ease,transform .2s ease,visibility .2s;}" +
    ":host(.is-open) .sa-panel{opacity:1;visibility:visible;pointer-events:auto;transform:none;}" +
    ".sa-panel.sa-expanded{width:min(480px,calc(100vw - 24px));height:min(820px,calc(100vh - 110px));" +
    "height:min(820px,calc(100dvh - 110px));}" +
    ".sa-frame{width:100%;height:100%;border:0;display:block;background:#fdf8f3;}" +
    ":host(.sa-left) .sa-launcher{right:auto;left:0;border-radius:50% 50% 50% 8px;}" +
    ":host(.sa-left) .sa-panel{right:auto;left:0;transform-origin:bottom left;}" +
    "@media (max-width:640px){" +
    ".sa-panel{position:fixed;top:0;right:0;bottom:0;left:0;width:100vw;height:100vh;height:100dvh;" +
    "border-radius:0;border:0;transform:translateY(16px);}" +
    ".sa-panel.sa-expanded{width:100vw;height:100vh;height:100dvh;}" +
    ":host(.is-open) .sa-launcher{display:none;}" +
    "}" +
    "</style>" +
    '<button class="sa-launcher" type="button" aria-label="گفتگو با پشتیبانی" aria-expanded="false">' +
    '<span class="sa-icon sa-icon-sparkle" aria-hidden="true">' +
    '<svg viewBox="0 0 24 24" width="28" height="28" fill="currentColor">' +
    '<path d="M12 2.5c.5 4.7 2.3 6.5 7 7-4.7.5-6.5 2.3-7 7-.5-4.7-2.3-6.5-7-7 4.7-.5 6.5-2.3 7-7z"/>' +
    '<path d="M19.3 15.4c.25 2.2 1.1 3.05 3.3 3.3-2.2.25-3.05 1.1-3.3 3.3-.25-2.2-1.1-3.05-3.3-3.3 2.2-.25 3.05-1.1 3.3-3.3z" opacity=".85"/>' +
    '<path d="M5.3 15.1c.2 1.7.85 2.35 2.55 2.55-1.7.2-2.35.85-2.55 2.55-.2-1.7-.85-2.35-2.55-2.55 1.7-.2 2.35-.85 2.55-2.55z" opacity=".7"/>' +
    "</svg>" +
    "</span>" +
    '<span class="sa-icon sa-icon-chevron" aria-hidden="true">' +
    '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="m6 9 6 6 6-6"/>' +
    "</svg>" +
    "</span>" +
    "</button>" +
    '<div class="sa-panel" role="dialog" aria-label="گفتگو با فروشگاه">' +
    '<iframe class="sa-frame" title="گفتگو با فروشگاه"></iframe>' +
    "</div>";

  var launcher = shadow.querySelector(".sa-launcher");
  var panel = shadow.querySelector(".sa-panel");
  var frame = shadow.querySelector(".sa-frame");

  function applyColor(value) {
    var color = overrideColor || normalizeColor(value);
    if (color) {
      state.color = color;
      host.style.setProperty("--sa-color", color);
    }
  }

  function applyPosition(value) {
    var position = overridePosition || (value === "left" || value === "right" ? value : null)
      || state.position;
    state.position = position;
    host.classList.toggle("sa-left", position === "left");
    if (position === "left") {
      host.style.left = "calc(20px + env(safe-area-inset-left, 0px))";
      host.style.right = "auto";
    } else {
      host.style.right = "calc(20px + env(safe-area-inset-right, 0px))";
      host.style.left = "auto";
    }
  }

  function setOpen(next) {
    state.open = next;
    host.classList.toggle("is-open", next);
    launcher.setAttribute("aria-expanded", next ? "true" : "false");
    if (next && !state.frameCreated) {
      state.frameCreated = true;
      frame.src = state.frameUrl;
    }
    if (next) {
      window.setTimeout(function () {
        try { frame.focus(); } catch (e) { /* ignore */ }
      }, 140);
    }
  }

  launcher.addEventListener("click", function () { setOpen(!state.open); });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && state.open) { setOpen(false); }
  });

  // The embed page (iframe) can ask the host page to close the panel or expand it.
  window.addEventListener("message", function (event) {
    if (!state.frameCreated || event.source !== frame.contentWindow) { return; }
    var data = event.data;
    if (!data || typeof data !== "object") { return; }
    if (data.type === "salesassistant:close") {
      setOpen(false);
    } else if (data.type === "salesassistant:expand") {
      panel.classList.toggle("sa-expanded", Boolean(data.expanded));
    }
  });

  // Per-shop appearance (color + position) is configured in the shop panel. If the host origin
  // is not in the shop's allowed origins the request is rejected and defaults are kept.
  if (window.fetch) {
    fetch(state.configUrl, { credentials: "omit" })
      .then(function (response) {
        if (!response.ok) {
          if (response.status === 403) {
            console.warn(
              "[SalesAssistant] این دامنه برای نمایش ویجت مجاز نیست؛ آن را در پنل فروشگاه به دامنه‌های مجاز اضافه کنید."
            );
          }
          return null;
        }
        return response.json();
      })
      .then(function (config) {
        if (!config) { return; }
        applyColor(config.widget_color);
        applyPosition(config.widget_position);
      })
      .catch(function () { /* offline / CORS blocked: keep the default look */ });
  }

  window.SalesAssistant = window.SalesAssistant || {
    open: function () { setOpen(true); },
    close: function () { setOpen(false); },
    toggle: function () { setOpen(!state.open); }
  };

  function mount() {
    if (document.body) { document.body.appendChild(host); }
  }
  if (document.body) {
    mount();
  } else {
    // Script pasted into <head> without defer: wait for the body to exist.
    document.addEventListener("DOMContentLoaded", mount);
  }
})();
