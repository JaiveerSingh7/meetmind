(() => {
  const decode = (value) => new TextDecoder().decode(
    Uint8Array.from(atob(value), (byte) => byte.charCodeAt(0))
  );
  for (const control of document.querySelectorAll("[data-meetmind-copy]")) {
    if (control.dataset.ready) continue;
    control.dataset.ready = "true";
    const button = control.querySelector("button");
    const status = control.querySelector("[role=status]");
    button.addEventListener("click", async () => {
      const text = decode(control.dataset.plain);
      try {
        if (control.dataset.rich && window.ClipboardItem) {
          const html = decode(control.dataset.rich);
          try {
            await navigator.clipboard.write([new ClipboardItem({
              "text/plain": new Blob([text], { type: "text/plain" }),
              "text/html": new Blob([html], { type: "text/html" }),
            })]);
          } catch {
            await navigator.clipboard.writeText(text);
          }
        } else {
          await navigator.clipboard.writeText(text);
        }
        status.textContent = "Copied";
      } catch {
        const field = control.querySelector("textarea");
        field.hidden = false;
        field.value = text;
        field.focus();
        field.select();
        status.textContent = "Press Ctrl+C or ⌘C to copy";
      }
    });
  }
})();
