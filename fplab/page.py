"""HTML page served to browsers: collects JavaScript-visible signals."""

PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>fingerprint-lab</title></head>
<body>
<h1>fingerprint-lab</h1>
<p>Client: <code id="client">__CLIENT__</code></p>
<pre id="out">collecting...</pre>
<script>
const TOKEN = "__TOKEN__";

function safe(fn) { try { return fn(); } catch (e) { return "error: " + e.message; } }

function webgl() {
  const canvas = document.createElement("canvas");
  const gl = canvas.getContext("webgl") || canvas.getContext("experimental-webgl");
  if (!gl) return { available: false };
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return {
    available: true,
    vendor: gl.getParameter(gl.VENDOR),
    renderer: gl.getParameter(gl.RENDERER),
    unmasked_vendor: info ? gl.getParameter(info.UNMASKED_VENDOR_WEBGL) : null,
    unmasked_renderer: info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : null,
  };
}

async function userAgentData() {
  const uad = navigator.userAgentData;
  if (!uad) return null;
  const low = { brands: uad.brands, mobile: uad.mobile, platform: uad.platform };
  try {
    low.high = await uad.getHighEntropyValues(
      ["platformVersion", "architecture", "bitness", "model", "fullVersionList"]);
  } catch (e) { low.high = "error: " + e.message; }
  return low;
}

async function permissionsConsistency() {
  // Old headless Chrome reported Notification.permission "denied" while the
  // Permissions API said "prompt". A real browser agrees with itself.
  if (!navigator.permissions || typeof Notification === "undefined") return null;
  try {
    const st = await navigator.permissions.query({ name: "notifications" });
    return { notification_permission: Notification.permission, permissions_api: st.state };
  } catch (e) { return "error: " + e.message; }
}

async function collect() {
  const s = {
    user_agent: navigator.userAgent,
    webdriver: navigator.webdriver,
    platform: navigator.platform,
    vendor: navigator.vendor,
    languages: navigator.languages,
    hardware_concurrency: navigator.hardwareConcurrency,
    device_memory: navigator.deviceMemory ?? null,
    max_touch_points: navigator.maxTouchPoints,
    plugins: safe(() => navigator.plugins.length),
    mime_types: safe(() => navigator.mimeTypes.length),
    pdf_viewer_enabled: navigator.pdfViewerEnabled ?? null,
    window_chrome: typeof window.chrome,
    screen: safe(() => ({ width: screen.width, height: screen.height,
      avail_width: screen.availWidth, avail_height: screen.availHeight,
      color_depth: screen.colorDepth, device_pixel_ratio: window.devicePixelRatio })),
    window: { inner: [innerWidth, innerHeight], outer: [outerWidth, outerHeight] },
    timezone: safe(() => Intl.DateTimeFormat().resolvedOptions().timeZone),
    webgl: safe(webgl),
    user_agent_data: await userAgentData(),
    permissions: await permissionsConsistency(),
  };
  const res = await fetch("/collect", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ token: TOKEN, signals: s }),
  });
  document.getElementById("out").textContent = JSON.stringify(s, null, 2);
  document.title = res.ok ? "done" : "collect failed";
}
collect().catch(e => { document.title = "error"; document.getElementById("out").textContent = e.stack; });
</script>
</body>
</html>
"""


def render(token: str, client: str) -> bytes:
    safe_client = "".join(ch for ch in client if ch.isalnum() or ch in "-_.")
    return PAGE.replace("__TOKEN__", token).replace("__CLIENT__", safe_client).encode()
