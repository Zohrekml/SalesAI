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
  var frameUrl = base + "/embed/" + encodeURIComponent(slug);

  var host = document.createElement("div");
  host.setAttribute("dir", "rtl");
  host.style.cssText = [
    "position:fixed", "bottom:20px", "left:20px", "z-index:2147483000",
    "font-family:Tahoma,'Segoe UI',sans-serif"
  ].join(";");

  var panel = document.createElement("div");
  panel.style.cssText = [
    "display:none", "position:absolute", "bottom:68px", "left:0",
    "width:min(380px,calc(100vw - 24px))", "height:min(600px,calc(100vh - 110px))",
    "background:#fff", "border-radius:16px", "overflow:hidden",
    "box-shadow:0 18px 50px rgba(15,23,42,.22)", "border:1px solid #e5e7eb"
  ].join(";");

  var frame = document.createElement("iframe");
  frame.title = "گفتگو با فروشگاه";
  frame.style.cssText = "width:100%;height:100%;border:0";
  panel.appendChild(frame);

  var button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", "گفتگو با پشتیبانی");
  button.setAttribute("aria-expanded", "false");
  button.style.cssText = [
    "width:58px", "height:58px", "border-radius:50%", "border:0", "cursor:pointer",
    "background:#2563eb", "color:#fff", "display:flex", "align-items:center",
    "justify-content:center", "box-shadow:0 8px 24px rgba(37,99,235,.4)"
  ].join(";");
  button.innerHTML =
    '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M21 11.5a8.4 8.4 0 0 1-8.5 8.5 8.7 8.7 0 0 1-3.9-.9L3 21l1.9-5.6a8.4 ' +
    '8.4 0 0 1-.9-3.9A8.5 8.5 0 0 1 12.5 3 8.4 8.4 0 0 1 21 11.5z"/></svg>';

  var open = false;
  button.addEventListener("click", function () {
    open = !open;
    panel.style.display = open ? "block" : "none";
    button.setAttribute("aria-expanded", open ? "true" : "false");
    if (open && !frame.src) {
      frame.src = frameUrl;
    }
  });

  host.appendChild(panel);
  host.appendChild(button);
  if (document.body) {
    document.body.appendChild(host);
  } else {
    // Script pasted into <head> without defer: wait for the body to exist.
    document.addEventListener("DOMContentLoaded", function () {
      document.body.appendChild(host);
    });
  }
})();
