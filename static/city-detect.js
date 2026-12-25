(() => {
  "use strict";
  const CITY_FIELDS = 'input[name="city"], input[name="candidate_city"]';
  const NOMINATIM = "https://nominatim.openstreetmap.org/reverse";

  function addStyles() {
    if (document.getElementById("city-detect-styles")) return;
    const style = document.createElement("style");
    style.id = "city-detect-styles";
    style.textContent = `
      .city-detect-row{display:flex;align-items:center;gap:6px;min-width:0;width:100%}
      .city-detect-row input{flex:1;min-width:0}
      .city-detect-button{height:28px;flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;gap:4px;padding:0 8px;border:1px solid #e4e9f2;border-radius:8px;background:#fff;color:#667085;font:600 11px/1 inherit;white-space:nowrap;cursor:pointer;box-shadow:none;transition:background .15s,border-color .15s,color .15s}
      .city-detect-button:hover{background:#fff5f4;border-color:#f1b8b2;color:#c52b21;transform:none;box-shadow:none}
      .city-detect-button:focus-visible{outline:3px solid #d92d2030;outline-offset:2px}
      .city-detect-button:disabled{opacity:.55;cursor:wait}
      .city-detect-button svg{width:13px;height:13px;display:block;flex:none}
      .city-detect-button.is-loading svg{animation:city-detect-spin 1s linear infinite}
      .city-detect-status{display:block;color:#667085;font-size:11px;font-weight:500;line-height:1.4;margin:5px 0 0}
      .city-detect-status:empty{display:none}
      @keyframes city-detect-spin{to{transform:rotate(360deg)}}
      @media(prefers-reduced-motion:reduce){.city-detect-button,.city-detect-button svg{animation:none;transition:none}}
    `;
    document.head.appendChild(style);
  }
  function cityFromAddress(a) {
    return a.city || a.town || a.village || a.municipality || a.city_district || a.county || "";
  }
  function addControls(input) {
    if (input.dataset.cityDetectReady === "1") return;
    const label = input.closest("label");
    if (!label || !input.parentNode) return;
    input.dataset.cityDetectReady = "1";
    const row = document.createElement("div");
    row.className = "city-detect-row";
    input.parentNode.insertBefore(row, input);
    row.appendChild(input);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "city-detect-button";
    button.setAttribute("aria-label", "Определить город по местоположению");
    button.title = "Определить город автоматически";
    button.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></svg><span>Авто</span>';
    row.appendChild(button);
    const status = document.createElement("small");
    status.className = "city-detect-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    label.appendChild(status);
    button.addEventListener("click", () => {
      if (!("geolocation" in navigator)) {
        status.textContent = "Автоопределение недоступно в этом браузере. Введите город вручную.";
        return;
      }
      button.disabled = true;
      button.classList.add("is-loading");
      status.textContent = "Определяем местоположение…";
      navigator.geolocation.getCurrentPosition(async (position) => {
        try {
          const { latitude, longitude } = position.coords;
          const url = new URL(NOMINATIM);
          url.search = new URLSearchParams({format:"jsonv2",lat:String(latitude),lon:String(longitude),zoom:"10",addressdetails:"1","accept-language":"ru"}).toString();
          const response = await fetch(url.toString(), {headers:{"Accept":"application/json"},signal:AbortSignal.timeout(10000)});
          if (!response.ok) throw new Error("geocoder");
          const result = await response.json();
          const city = cityFromAddress(result.address || {});
          if (!city) throw new Error("city");
          input.value = city;
          input.dispatchEvent(new Event("input", {bubbles:true}));
          input.dispatchEvent(new Event("change", {bubbles:true}));
          status.textContent = "Город подставлен: " + city + ". Проверьте его перед поиском.";
        } catch (_) {
          status.textContent = "Не получилось найти город. Можно указать его вручную.";
        } finally {
          button.disabled = false;
          button.classList.remove("is-loading");
        }
      }, (error) => {
        const messages = {
          1:"Доступ к геолокации не разрешён. Можно ввести город вручную.",
          2:"Местоположение сейчас недоступно. Попробуйте ещё раз или введите город.",
          3:"Не удалось определить местоположение вовремя. Попробуйте ещё раз."
        };
        status.textContent = messages[error.code] || "Не удалось определить город. Введите его вручную.";
        button.disabled = false;
        button.classList.remove("is-loading");
      }, {enableHighAccuracy:false,timeout:15000,maximumAge:300000});
    });
  }
  function init() {
    addStyles();
    document.querySelectorAll(CITY_FIELDS).forEach(addControls);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, {once:true});
  else init();
})();