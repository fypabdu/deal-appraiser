document.getElementById("appraise-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const resultEl = document.getElementById("result");
  const errorEl = document.getElementById("error");
  resultEl.style.display = "none";
  errorEl.style.display = "none";

  const price = parseFloat(document.getElementById("price").value);
  const payload = {
    title: document.getElementById("title").value,
    description: document.getElementById("description").value,
    price_lkr: price,
    source_url: document.getElementById("url").value,
  };

  try {
    const resp = await fetch("/appraise", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || "Request failed");
    }
    const data = await resp.json();
    const bannerEl = document.getElementById("thin-market-banner");
    if (data.verdict === "insufficient_data") {
      bannerEl.style.display = "block";
      resultEl.style.display = "none";
    } else {
      bannerEl.style.display = "none";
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
