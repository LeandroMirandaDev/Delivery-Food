// Alterna entre claro e escuro e lembra a escolha.
// O tema inicial é aplicado por um script curto no <head> para evitar "piscar".
(function () {
  const raiz = document.documentElement;

  function aplicar(tema) {
    raiz.dataset.theme = tema;
    raiz.dataset.bsTheme = tema;
    try { localStorage.setItem("tema", tema); } catch (e) { /* modo privado */ }
    document.querySelectorAll("[data-tema-toggle]").forEach((botao) => {
      const escuro = tema === "dark";
      botao.setAttribute("aria-pressed", String(escuro));
      botao.setAttribute("aria-label", escuro ? "Usar tema claro" : "Usar tema escuro");
      botao.title = botao.getAttribute("aria-label");
    });
  }

  document.addEventListener("click", (evento) => {
    const botao = evento.target.closest("[data-tema-toggle]");
    if (!botao) return;
    evento.preventDefault();
    aplicar(raiz.dataset.theme === "dark" ? "light" : "dark");
  });

  aplicar(raiz.dataset.theme || "light");
})();

// Painel de redes sociais na barra superior
(function () {
  const grupo = document.querySelector("[data-redes]");
  if (!grupo) return;
  const botao = grupo.querySelector("[data-redes-botao]");
  const painel = grupo.querySelector(".redes-painel");

  function abrir(sim) {
    botao.setAttribute("aria-expanded", String(sim));
    painel.hidden = !sim;
    if (sim) painel.querySelector("a")?.focus({ preventScroll: true });
  }

  botao.addEventListener("click", () => abrir(painel.hidden));
  document.addEventListener("click", (e) => { if (!grupo.contains(e.target)) abrir(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !painel.hidden) { abrir(false); botao.focus(); }
  });
})();

// Avisos: fecham no botão ou sozinhos depois de alguns segundos
(function () {
  document.querySelectorAll("[data-aviso]").forEach((aviso, i) => {
    const fechar = () => aviso.remove();
    aviso.querySelector("[data-aviso-fechar]")?.addEventListener("click", fechar);
    setTimeout(fechar, 6000 + i * 800);
  });
})();
