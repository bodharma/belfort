window.BelfortModelSettings = (() => {
  const menu = document.getElementById("llmProvider");
  const status = document.getElementById("llmStatus");
  const key = "belfort.llmProvider";
  let model = "", state = "loading";
  try {
    if (localStorage.getItem(key) === "openrouter") menu.value = "openrouter";
  } catch { /* The choice still works for this page when browser storage is disabled. */ }

  function render() {
    status.hidden = menu.value === "local";
    if (status.hidden) return;
    if (model) status.textContent = "OpenRouter · " + model + ". Sends transcript excerpts, relevant prior handoffs, customer history and cited company passages to this cloud model.";
    else if (state === "loading") status.textContent = "Checking OpenRouter setup…";
    else if (state === "error") status.textContent = "Could not check model settings. Reload this page or select Local model.";
    else status.textContent = "Ask your technical teammate to configure the OpenRouter key and model, then reload. Choose Local model to use your laptop.";
  }
  menu.onchange = () => {
    try { localStorage.setItem(key, menu.value); } catch { /* Session-only preference. */ }
    render();
  };
  render();
  fetch("/api/model-settings", {method:"POST"}).then(async response => {
    if (!response.ok) throw Error();
    model = (await response.json()).openrouter_model;
    state = "loaded";
  }).catch(() => { state = "error"; }).finally(render);
  return {ready: () => !!model};
})();
