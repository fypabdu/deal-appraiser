(() => {
  const urlInput    = document.getElementById("url-lookup");
  const lookupBtn   = document.getElementById("lookup-btn");
  const statusEl    = document.getElementById("lookup-status");
  const titleEl     = document.getElementById("title");
  const descEl      = document.getElementById("description");
  const priceEl     = document.getElementById("price");
  const resultEl    = document.getElementById("result");
  const errorEl     = document.getElementById("error");
  const bannerEl    = document.getElementById("thin-market-banner");
  const chartsEl    = document.getElementById("charts");

  function setStatus(msg, cls) {
    statusEl.textContent = msg;
    statusEl.className = cls || "";
  }

  function markPrefilled(el, yes) {
    el.classList.toggle("prefilled", yes);
  }

  // ----------------------------------------------------------------- lookup
  async function doLookup() {
    const url = urlInput.value.trim();
    if (!url) { setStatus("Paste an ikman.lk URL first.", "err"); return; }

    lookupBtn.disabled = true;
    setStatus("Fetching ad details...", "loading");
    try {
      const resp = await fetch("/fetch-ad?" + new URLSearchParams({ url }));
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${resp.status}`);
      }
      const data = await resp.json();
      titleEl.value = data.title;
      descEl.value  = data.description;
      priceEl.value = data.price_lkr;
      // Overwrite the URL field with the canonical form returned by the server
      urlInput.value = data.source_url;
      [titleEl, descEl, priceEl].forEach(el => markPrefilled(el, true));
      setStatus("Details loaded. Review and click Appraise.", "ok");
    } catch (err) {
      setStatus(err.message, "err");
    } finally {
      lookupBtn.disabled = false;
    }
  }

  lookupBtn.addEventListener("click", doLookup);

  // Allow pressing Enter in the URL field to trigger lookup
  urlInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); doLookup(); }
  });

  // Remove "prefilled" highlight when the user starts editing a field
  [titleEl, descEl, priceEl].forEach(el => {
    el.addEventListener("input", () => markPrefilled(el, false));
  });

  // ----------------------------------------------------------------- submit
  document.getElementById("appraise-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    resultEl.style.display = "none";
    errorEl.style.display  = "none";
    bannerEl.style.display = "none";
    if (chartsEl) chartsEl.style.display = "none";

    const url         = urlInput.value.trim();
    const title       = titleEl.value.trim();
    const description = descEl.value.trim();
    const price       = parseFloat(priceEl.value);

    // Validate: need either a URL (backend will fetch) or all three manual fields
    const hasManual = title && description && !isNaN(price) && price > 0;
    const hasUrl    = Boolean(url);
    if (!hasUrl && !hasManual) {
      errorEl.textContent = "Provide an ikman.lk URL or fill in the title, description and price manually.";
      errorEl.style.display = "block";
      return;
    }

    const payload = { source_url: url || "manual://" + Date.now() };
    if (title)       payload.title       = title;
    if (description) payload.description = description;
    if (!isNaN(price) && price > 0) payload.price_lkr = price;

    try {
      const resp = await fetch("/appraise", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `Request failed (HTTP ${resp.status})`);
      }
      const data = await resp.json();
      if (data.verdict === "insufficient_data") {
        bannerEl.style.display = "block";
      } else {
        resultEl.className = "verdict-" + data.verdict;
        resultEl.textContent = data.rendered_text;
        resultEl.style.display = "block";
        if (data.chart_data && typeof renderCharts === "function") {
          renderCharts(data, data.chart_data);
        }
      }
    } catch (err) {
      errorEl.textContent = err.message;
      errorEl.style.display = "block";
    }
  });
})();
