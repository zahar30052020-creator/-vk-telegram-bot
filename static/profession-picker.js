(() => {
  "use strict";
  const roots = document.querySelectorAll("[data-profession-picker]");
  roots.forEach((root) => {
    const input = root.querySelector("[data-profession-input]");
    const value = root.querySelector("[data-profession-value]");
    const options = root.querySelector("[data-profession-options]");
    const hint = root.querySelector("[data-profession-hint]");
    const vacancies = root.querySelector("[data-profession-vacancies]");
    if (!input || !value || !options) return;
    let timer = null;
    let hoverTimer = null;
    let requestId = 0;
    let activeIndex = -1;
    const initial = value.value.trim();
    if (initial) input.value = initial;

    function closeOptions() {
      options.hidden = true;
      input.setAttribute("aria-expanded", "false");
      activeIndex = -1;
    }
    function selectProfession(title) {
      value.value = title;
      input.value = title;
      closeOptions();
      hint.textContent = "Выбрано: " + title + ". Можно изменить выбор, начав вводить другое название.";
      loadMatches(title, true);
    }
    function renderOptions(items) {
      options.replaceChildren();
      if (!items.length) {
        const empty = document.createElement("div");
        empty.className = "profession-option-empty";
        empty.textContent = "Ничего не найдено. Попробуйте другое название.";
        options.appendChild(empty);
      } else {
        items.forEach((title, index) => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "profession-option";
          button.setAttribute("role", "option");
          button.setAttribute("aria-selected", "false");
          button.textContent = title;
          button.addEventListener("mousedown", (event) => event.preventDefault());
          button.addEventListener("click", () => selectProfession(title));
          options.appendChild(button);
        });
      }
      options.hidden = false;
      input.setAttribute("aria-expanded", "true");
      activeIndex = -1;
    }
    function renderVacancies(items, selectedTitle) {
      if (!vacancies) return;
      vacancies.replaceChildren();
      const heading = document.createElement("b");
      heading.textContent = "Вакансии по запросу: " + selectedTitle;
      vacancies.appendChild(heading);
      if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "muted";
        empty.textContent = "Пока нет опубликованных вакансий по этому запросу. Вы всё равно можете выбрать профессию — новые предложения появятся здесь позже.";
        vacancies.appendChild(empty);
      } else {
        const list = document.createElement("div");
        list.className = "profession-vacancy-list";
        items.forEach((item) => {
          const link = document.createElement("a");
          link.href = "/vacancy/" + encodeURIComponent(item.id);
          const title = document.createElement("strong");
          title.textContent = item.title;
          const meta = document.createElement("span");
          const parts = [item.city || "Город не указан"];
          if (item.salary_min || item.salary_max) {
            const salary = item.salary_min && item.salary_max
              ? item.salary_min.toLocaleString("ru-RU") + "–" + item.salary_max.toLocaleString("ru-RU") + " ₽"
              : (item.salary_min || item.salary_max).toLocaleString("ru-RU") + " ₽";
            parts.push(salary);
          }
          meta.textContent = parts.join(" · ");
          link.append(title, meta);
          list.appendChild(link);
        });
        vacancies.appendChild(list);
      }
      vacancies.hidden = false;
    }
    async function loadMatches(query, selected) {
      if (!vacancies || query.trim().length < 2) {
        if (vacancies && !selected) vacancies.hidden = true;
        return;
      }
      const current = ++requestId;
      try {
        const response = await fetch("/api/professions?q=" + encodeURIComponent(query), {
          headers: {"Accept":"application/json"},
          credentials: "same-origin"
        });
        if (!response.ok) throw new Error("search");
        const data = await response.json();
        if (current !== requestId) return;
        renderVacancies(data.vacancies || [], query);
      } catch (_) {
        if (selected) {
          vacancies.hidden = false;
          vacancies.textContent = "Не удалось загрузить вакансии. Профессию можно сохранить и посмотреть предложения позже.";
        }
      }
    }
    async function search(query) {
      const current = ++requestId;
      try {
        const response = await fetch("/api/professions?q=" + encodeURIComponent(query), {
          headers: {"Accept":"application/json"},
          credentials: "same-origin"
        });
        if (!response.ok) throw new Error("search");
        const data = await response.json();
        if (current !== requestId) return;
        renderOptions(data.professions || []);
        if (query.trim().length >= 2) renderVacancies(data.vacancies || [], query);
        else if (vacancies) vacancies.hidden = true;
      } catch (_) {
        if (hint) hint.textContent = "Не удалось загрузить список. Проверьте соединение и попробуйте ещё раз.";
      }
    }
    input.addEventListener("focus", () => {
      // Keep the list collapsed on focus; suggestions appear after typing or delayed hover.
    });
    input.addEventListener("pointerenter", () => {
      const query = input.value.trim();
      if (!query) return;
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => {
        if (input.matches(":hover") && input.value.trim()) search(input.value.trim());
      }, 350);
    });
    input.addEventListener("pointerleave", () => {
      clearTimeout(hoverTimer);
    });
    input.addEventListener("input", () => {
      value.value = "";
      if (hint) hint.textContent = "Выберите один вариант из списка — произвольный текст не сохранится.";
      clearTimeout(timer);
      clearTimeout(hoverTimer);
      const query = input.value.trim();
      if (!query) {
        closeOptions();
        if (vacancies) vacancies.hidden = true;
        return;
      }
      timer = setTimeout(() => search(query), 100);
    });
    input.addEventListener("keydown", (event) => {
      const buttons = Array.from(options.querySelectorAll("button.profession-option"));
      if (event.key === "ArrowDown" && !options.hidden && buttons.length) {
        event.preventDefault();
        activeIndex = (activeIndex + 1) % buttons.length;
      } else if (event.key === "ArrowUp" && !options.hidden && buttons.length) {
        event.preventDefault();
        activeIndex = (activeIndex - 1 + buttons.length) % buttons.length;
      } else if (event.key === "Enter" && !options.hidden && activeIndex >= 0) {
        event.preventDefault();
        buttons[activeIndex].click();
      } else if (event.key === "Escape") {
        closeOptions();
      }
      buttons.forEach((button, index) => {
        button.classList.toggle("is-active", index === activeIndex);
        button.setAttribute("aria-selected", index === activeIndex ? "true" : "false");
      });
    });
    input.addEventListener("blur", () => setTimeout(closeOptions, 120));
    const form = root.closest("form");
    if (form) {
      form.addEventListener("submit", (event) => {
        if (root.closest("[hidden]")) return;
        if (!value.value.trim()) {
          event.preventDefault();
          if (hint) hint.textContent = "Сначала выберите профессию из выпадающего списка.";
          input.focus();
          search(input.value.trim());
        }
      });
    }
    closeOptions();
    if (initial) loadMatches(initial, true);
  });
})();