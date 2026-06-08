document.getElementById("appraise-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const resultEl = document.getElementById("result");
  const errorEl = document.getElementById("error");
  resultEl.style.display = "none";
  errorEl.style.display = "none";

  const payload = {
    title: document.getElementById("title").value,
    description: document.getElementById("description").value,
    price_lkr: parseFloat(document.getElementById("price").value),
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
    resultEl.className = "verdict-" + data.verdict;
    resultEl.textContent = data.rendered_text;
    resultEl.style.display = "block";
  } catch (err) {
    errorEl.textContent = err.message;
    errorEl.style.display = "block";
  }
});
