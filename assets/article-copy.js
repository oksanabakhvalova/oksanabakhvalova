(() => {
  "use strict";
  document.querySelectorAll(".journal-prompt").forEach((panel) => {
    const button = panel.querySelector(".journal-prompt-copy");
    const prompt = panel.querySelector(".journal-prompt-text");
    const status = panel.querySelector(".journal-prompt-status");
    if (!button || !prompt || !status) return;
    button.hidden = false;
    button.addEventListener("click", async () => {
      const text = Array.from(prompt.querySelectorAll("p"), p => p.textContent.trim()).join("\n\n");
      if (!text) return;
      try {
        if (!navigator.clipboard?.writeText) throw new Error("Clipboard unavailable");
        await navigator.clipboard.writeText(text);
        button.textContent = "Скопировано";
        status.textContent = "Промпт в буфере обмена.";
      } catch {
        const selection = window.getSelection();
        if (selection) {
          const range = document.createRange();
          range.selectNodeContents(prompt);
          selection.removeAllRanges();
          selection.addRange(range);
          button.textContent = "Выделено";
          status.textContent = "Текст выделен. Нажмите Ctrl+C или ⌘C, чтобы скопировать.";
        } else {
          status.textContent = "Выделите текст промпта и скопируйте вручную.";
        }
      }
    });
  });
})();
