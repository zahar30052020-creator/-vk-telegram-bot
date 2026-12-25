(() => {
  "use strict";
  const CITY_FIELDS = 'input[name="city"], input[name="candidate_city"]';
  const NOMINATIM = "https://nominatim.openstreetmap.org/reverse";

  function cityFromAddress(address) {
    return address.city || address.town || address.village ||
      address.municipality || address.city_district || address.county || "";
  }

  function addControls(input) {
    if (input.dataset.cityDetectReady === "1") return;
    input.dataset.cityDetectReady = "1";
    const label = input.closest("label");
    if (!label) return;

    const row = document.createElement("div");
    row.className = "city-detect-row";
    input.parentNode.insertBefore(row, input);
    row.appendChild(input);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "city-detect-button";
    button.textContent = "📍 Определить город";
    button.setAttribute("aria-label", "Определить город по местоположению устройства");
    row.appendChild(button);

    const status = document.createElement("small");
    status.className = "city-detect-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    label.insertAdjacentElement("afterend", status);

    button.addEventListener("click", () => {
      if (!("geolocation" in navigator)) {
        status.textContent = "Браузер не поддерживает определение местоположения.";
        return;
      }
      button.disabled = true;
      status.textContent = "Определяем город… Разрешите доступ к местоположению в браузере.";
      navigator.geolocation.getCurrentPosition(async (position) => {
        try {
          const { latitude, longitude } = position.coords;
          const url = new URL(NOMINATIM);
          url.search = new URLSearchParams({
            format: "jsonv2",
            lat: String(latitude),
            lon: String(longitude),
            zoom: "10",
            addressdetails: "1",
            "accept-language": "ru"
          }).toString();
          const response = await fetch(url.toString(), {
            headers: { "Accept": "application/json" },
            signal: AbortSignal.timeout(10000)
          });
          if (!response.ok) throw new Error("geocoder");
          const result = await response.json();
          const city = cityFromAddress(result.address || {});
          if (!city) throw new Error("city");
          input.value = city;
          input.dispatchEvent(new Event("input", { bubbles: true }));
          input.dispatchEvent(new Event("change", { bubbles: true }));
          status.textContent = "Город определён: " + city + ". Проверьте и при необходимости исправьте.";
        } catch (_) {
          status.textContent = "Не удалось определить город. Введите его вручную.";
        } finally {
          button.disabled = false;
        }
      }, (error) => {
        const messages = {
          1: "Доступ запрещён. Разрешите местоположение в настройках браузера или введите город вручную.",
          2: "Местоположение недоступно. Проверьте GPS и подключение.",
          3: "Время ожидания истекло. Попробуйте ещё раз."
        };
        status.textContent = messages[error.code] || "Не удалось определить местоположение.";
        button.disabled = false;
      }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 });
    });
  }

  function init() {
    document.querySelectorAll(CITY_FIELDS).forEach(addControls);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();