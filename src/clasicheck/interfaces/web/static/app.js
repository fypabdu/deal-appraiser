(() => {
  // ---- element refs ----
  const urlInput      = document.getElementById("url-lookup");
  const lookupBtn     = document.getElementById("lookup-btn");
  const statusEl      = document.getElementById("lookup-status");
  const titleEl       = document.getElementById("title");
  const descEl        = document.getElementById("description");
  const priceEl       = document.getElementById("price");
  const submitBtn     = document.querySelector("#appraise-form button[type=submit]");
  const resultEl      = document.getElementById("result");
  const errorEl       = document.getElementById("error");
  const bannerEl      = document.getElementById("thin-market-banner");
  const comparablesEl = document.getElementById("comparables");
  const compBodyEl    = document.getElementById("comparables-body");
  const chartsEl      = document.getElementById("charts");
  const progressEl    = document.getElementById("progress");

  // ---- helpers ----
  function setStatus(msg, cls) {
    statusEl.textContent = msg;
    statusEl.className = cls || "";
  }

  function setProgress(msg) {
    if (!progressEl) return;
    progressEl.textContent = msg;
    progressEl.style.display = msg ? "block" : "none";
  }

  function clearResults() {
    resultEl.style.display   = "none";
    errorEl.style.display    = "none";
    bannerEl.style.display   = "none";
    comparablesEl.style.display = "none";
    if (chartsEl) chartsEl.style.display = "none";
    setProgress("");
  }

  function showError(msg) {
    setProgress("");
    errorEl.textContent = msg;
    errorEl.style.display = "block";
  }

  function markPrefilled(el, yes) {
    el.classList.toggle("prefilled", yes);
  }

  // ---- format helpers ----
  function fmtPrice(n) {
    return "LKR " + Number(n).toLocaleString("en-LK", { maximumFractionDigits: 0 });
  }

  function fmtPct(score) {
    return Math.round(score * 100) + "%";
  }

  // ---- comparables table ----
  function renderComparables(comps) {
    if (!comps || comps.length === 0) {
      comparablesEl.style.display = "none";
      return;
    }
    compBodyEl.innerHTML = "";
    comps.forEach((c) => {
      const brand = c.brand && c.brand !== "unknown" ? c.brand : "";
      const model = c.model && c.model !== "unknown" ? c.model : "";
      const name  = [brand, model].filter(Boolean).join(" ") || "Laptop";
      const barW  = Math.round(c.similarity_score * 80);
      const ramStr  = c.ram_gb   ? c.ram_gb + " GB"        : "-";
      const storStr = c.storage_gb
        ? c.storage_gb + " GB " + (c.storage_type || "")
        : "-";
      const cond    = c.condition || "-";
      const dateStr = c.listed_at ? c.listed_at.slice(0, 7) : "-";   // "YYYY-MM"

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><a class="comp-link" href="${c.source_url}" target="_blank" rel="noopener">${name}</a></td>
        <td>${fmtPrice(c.price_lkr)}</td>
        <td>${ramStr}</td>
        <td>${storStr}</td>
        <td>${cond}</td>
        <td>${dateStr}</td>
        <td>
          <span class="sim-bar" style="width:${barW}px"></span>${fmtPct(c.similarity_score)}
        </td>`;
      compBodyEl.appendChild(tr);
    });
    comparablesEl.style.display = "block";
  }

  // ---- lookup ----
  async function doLookup() {
    const url = urlInput.value.trim();
    if (!url) {
      setStatus("Paste an ikman.lk URL first.", "err");
      return;
    }
    lookupBtn.disabled = true;
    setStatus("Fetching ad details from ikman.lk...", "loading");
    try {
      const resp = await fetch("/fetch-ad?" + new URLSearchParams({ url }));
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        throw new Error(err.detail || `Server returned HTTP ${resp.status}`);
      }
      const data = await resp.json();
      titleEl.value  = data.title;
      descEl.value   = data.description;
      priceEl.value  = data.price_lkr;
      urlInput.value = data.source_url;
      [titleEl, descEl, priceEl].forEach((el) => markPrefilled(el, true));
      setStatus("Ad details loaded. Review below, then click Appraise.", "ok");
    } catch (err) {
      setStatus("Could not fetch ad: " + err.message, "err");
    } finally {
      lookupBtn.disabled = false;
    }
  }

  lookupBtn.addEventListener("click", doLookup);
  urlInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); doLookup(); }
  });
  [titleEl, descEl, priceEl].forEach((el) => {
    el.addEventListener("input", () => markPrefilled(el, false));
  });

  // ---- appraise submit ----
  document.getElementById("appraise-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearResults();

    const url         = urlInput.value.trim();
    const title       = titleEl.value.trim();
    const description = descEl.value.trim();
    const price       = parseFloat(priceEl.value);

    const hasManual = title && description && !isNaN(price) && price > 0;
    const hasUrl    = Boolean(url);
    if (!hasUrl && !hasManual) {
      showError(
        "Provide an ikman.lk URL (and click Lookup), or fill in the title, description and price manually."
      );
      return;
    }

    // Build request: omit fields the backend can auto-fetch from the URL
    const payload = { source_url: url || "manual://" + Date.now() };
    if (title)                          payload.title       = title;
    if (description)                    payload.description = description;
    if (!isNaN(price) && price > 0)     payload.price_lkr   = price;

    submitBtn.disabled = true;
    setProgress("Appraising listing -- this may take a few seconds...");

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
      setProgress("");

      if (data.verdict === "insufficient_data") {
        bannerEl.style.display = "block";
      } else {
        resultEl.className   = "verdict-" + data.verdict;
        resultEl.textContent = data.rendered_text;
        resultEl.style.display = "block";
        renderComparables(data.comparables || []);
        if (data.chart_data && typeof renderCharts === "function") {
          renderCharts(data, data.chart_data);
        }
      }
    } catch (err) {
      showError(err.message);
    } finally {
      submitBtn.disabled = false;
    }
  });
})();
