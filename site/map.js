// Interactive 17-district choropleth map: mode switching, zoom/pan, and district readout.
(() => {
  const box = document.querySelector(".map");
  const svg = box.querySelector("svg");
  const picked = document.querySelector(".picked");
  const [, , width, height] = svg.getAttribute("viewBox").split(" ").map(Number);
  const hint = picked.textContent;
  let view = { x: 0, y: 0, zoom: 1 };
  let chosen = null;

  function draw() {
    const [w, h] = [width / view.zoom, height / view.zoom];
    view.x = Math.min(Math.max(view.x, 0), width - w);
    view.y = Math.min(Math.max(view.y, 0), height - h);
    svg.setAttribute("viewBox", `${view.x} ${view.y} ${w} ${h}`);
    svg.style.setProperty("--zoom", view.zoom);
    svg.style.touchAction = view.zoom > 1 ? "none" : "pan-y";
    box.querySelector('[data-zoom="out"]').disabled = view.zoom === 1;
    box.querySelector('[data-zoom="in"]').disabled = view.zoom === 4;
  }

  function zoom(factor) {
    const next = Math.min(Math.max(view.zoom * factor, 1), 4);
    view.x += width / view.zoom / 2 - width / next / 2;
    view.y += height / view.zoom / 2 - height / next / 2;
    view.zoom = next;
    draw();
  }

  function showPicked(item) {
    const d = item.dataset;
    const text = d[box.dataset.mode] || d.summary;
    picked.textContent = text;
    if (d.href) {
      picked.append(" ");
      const link = document.createElement("a");
      link.href = d.href;
      link.textContent = "Detail mestskej časti →";
      picked.append(link);
    }
  }

  function choose(item) {
    chosen?.classList.remove("chosen");
    chosen = item;
    if (!item) { picked.textContent = hint; return; }
    item.classList.add("chosen");
    item.parentNode.append(item); // draw selected district outline above neighbours
    showPicked(item);
  }

  function mode(name) {
    box.dataset.mode = name;
    document.querySelectorAll(".legend").forEach((line) => { line.hidden = line.dataset.for !== name; });
    if (chosen) {
      showPicked(chosen);
    } else {
      picked.textContent = hint;
    }
  }

  let start = null;
  svg.addEventListener("pointerdown", (event) => {
    start = { x: event.clientX, y: event.clientY, view: { ...view }, moved: false };
  });
  addEventListener("pointermove", (event) => {
    if (!start) return;
    const [dx, dy] = [event.clientX - start.x, event.clientY - start.y];
    if (Math.hypot(dx, dy) > 6) start.moved = true;
    if (!start.moved || view.zoom === 1) return;
    const scale = width / view.zoom / svg.clientWidth;
    view.x = start.view.x - dx * scale;
    view.y = start.view.y - dy * scale;
    draw();
  });
  addEventListener("pointerup", (event) => {
    if (start && !start.moved) {
      const target = document.elementFromPoint(event.clientX, event.clientY)?.closest(".district");
      if (target) choose(target);
    }
    start = null;
  });
  addEventListener("pointercancel", () => { start = null; });
  box.addEventListener("click", (event) => {
    const button = event.target.closest("[data-zoom]");
    if (button) zoom(button.dataset.zoom === "in" ? 2 : 0.5);
  });
  document.querySelectorAll('[name="mapa"]').forEach((input) => {
    input.addEventListener("change", () => mode(input.value));
    if (input.checked) mode(input.value);
  });
  draw();
})();
