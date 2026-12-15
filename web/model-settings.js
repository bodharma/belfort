window.BelfortModelSettings = (() => {
  const menu = document.getElementById("llmProvider");
  const status = document.getElementById("llmStatus");
  const keys = document.getElementById("providerKeys");
  const preference = "belfort.llmProvider";
  let configured = {}, model = "", state = "loading";
  try {
    if (localStorage.getItem(preference) === "local") menu.value = "local";
  } catch { /* The preference still works for the open page. */ }

  function render() {
    status.hidden = menu.value === "local";
    if (state === "loading") status.textContent = "Checking model settings…";
    else if (state === "error") status.textContent = "Could not read settings. Reload this page or choose Local model.";
    else status.textContent = "OpenRouter · " + model + ". Sends transcript excerpts, relevant prior handoffs, customer history and cited passages to the cloud." +
      (configured.OpenRouter ? "" : " Add your OpenRouter API key in Settings before capture.");
  }

  for (const name of ["OpenRouter", "AssemblyAI", "Deepgram"]) {
    const form = document.createElement("form"), label = document.createElement("label");
    const input = document.createElement("input"), button = document.createElement("button"), note = document.createElement("small");
    form.dataset.provider = name;
    input.type = "password"; input.autocomplete = "off"; input.required = true; input.maxLength = 512;
    input.spellcheck = false; input.id = "key" + name;
    label.htmlFor = input.id; label.textContent = name + " API key";
    button.type = "submit"; button.textContent = "Save"; button.disabled = true;
    button.setAttribute("aria-label", "Save " + name + " key");
    note.id = "keyStatus" + name; note.setAttribute("role", "status"); input.setAttribute("aria-describedby", note.id);
    form.append(label, input, button, note); keys.append(form);
    form.onsubmit = async event => {
      event.preventDefault();
      if (button.disabled) return;
      button.disabled = true; input.disabled = true;
      note.textContent = "Saving…";
      try {
        const response = await fetch("/api/provider-keys/" + name, {method:"PUT", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({key:input.value.trim()})});
        if (!response.ok) throw Error();
        configured[name] = true; input.value = ""; note.textContent = "Saved on this laptop";
        render();
      } catch {
        note.textContent = "Could not save. Check the key and try again.";
      } finally { button.disabled = false; input.disabled = false; }
    };
  }
  menu.onchange = () => {
    try { localStorage.setItem(preference, menu.value); } catch { /* Session-only preference. */ }
    render();
  };
  render();
  fetch("/api/model-settings", {method:"POST"}).then(async response => {
    if (!response.ok) throw Error();
    const settings = await response.json();
    model = settings.openrouter_model === "anthropic/claude-sonnet-5.5" ? "Claude Sonnet 5.5" : settings.openrouter_model;
    configured = settings.configured;
    for (const form of keys.querySelectorAll("form")) {
      const name = form.dataset.provider;
      form.querySelector("small").textContent = configured[name] ? "Configured" : "No key configured";
      form.querySelector("button").disabled = false;
    }
    state = "loaded";
  }).catch(() => { state = "error"; }).finally(render);
  return {ready: () => !!configured.OpenRouter};
})();
