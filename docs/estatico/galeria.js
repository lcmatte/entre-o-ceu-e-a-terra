// Visualizador de imagens em tela cheia (toque/clique na imagem para ampliar).
(function () {
  var itens = window.GALERIA || [];
  if (!itens.length) return;

  var dlg = document.createElement("dialog");
  dlg.className = "visualizador";
  dlg.innerHTML =
    '<button class="fechar" aria-label="Fechar">×</button>' +
    '<button class="anterior" aria-label="Anterior">‹</button>' +
    '<img alt=""><p></p>' +
    '<button class="seguinte" aria-label="Próxima">›</button>';
  document.body.appendChild(dlg);

  var img = dlg.querySelector("img");
  var leg = dlg.querySelector("p");
  var atual = 0;
  var varias = itens.length > 1;
  dlg.querySelector(".anterior").hidden = !varias;
  dlg.querySelector(".seguinte").hidden = !varias;

  function mostrar(i) {
    atual = (i + itens.length) % itens.length;
    img.src = itens[atual].src;
    img.alt = itens[atual].legenda;
    leg.textContent = itens[atual].legenda;
  }

  document.querySelectorAll("[data-galeria-item]").forEach(function (el) {
    el.addEventListener("click", function () {
      mostrar(parseInt(el.getAttribute("data-galeria-item"), 10));
      dlg.showModal();
    });
  });

  dlg.querySelector(".fechar").onclick = function () { dlg.close(); };
  dlg.querySelector(".anterior").onclick = function (ev) { ev.stopPropagation(); mostrar(atual - 1); };
  dlg.querySelector(".seguinte").onclick = function (ev) { ev.stopPropagation(); mostrar(atual + 1); };
  dlg.addEventListener("click", function (ev) { if (ev.target === dlg || ev.target === img) dlg.close(); });
  document.addEventListener("keydown", function (ev) {
    if (!dlg.open) return;
    if (ev.key === "ArrowLeft") mostrar(atual - 1);
    if (ev.key === "ArrowRight") mostrar(atual + 1);
  });

  // deslizar o dedo para trocar de imagem
  var x0 = null;
  dlg.addEventListener("touchstart", function (ev) { x0 = ev.touches[0].clientX; }, { passive: true });
  dlg.addEventListener("touchend", function (ev) {
    if (x0 === null || !varias) return;
    var dx = ev.changedTouches[0].clientX - x0;
    if (Math.abs(dx) > 50) mostrar(atual + (dx < 0 ? 1 : -1));
    x0 = null;
  });
})();
