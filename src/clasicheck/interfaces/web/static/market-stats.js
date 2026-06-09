(() => {
  const C = {
    navy:   "#16213e",
    blue:   "#1565c0",
    green:  "#2e7d32",
    red:    "#c62828",
    orange: "#e65100",
    teal:   "#00695c",
    purple: "#4a148c",
    grey:   "#546e7a",
  };

  const COND_COLORS = { new: C.green, used: C.blue, refurbished: C.orange, unknown: C.grey };

  function condColor(label) {
    return COND_COLORS[label.toLowerCase()] || C.grey;
  }

  const BASE_LAYOUT = {
    paper_bgcolor: "transparent",
    plot_bgcolor:  "transparent",
    font: { family: "system-ui, sans-serif", color: "#1a1a2e", size: 12 },
  };

  const CFG = { displayModeBar: false, responsive: true };

  function fmtLKR(n) {
    return "LKR " + Number(n).toLocaleString("en-LK", { maximumFractionDigits: 0 });
  }

  function capFirst(s) {
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  async function loadStats() {
    const loadingEl = document.getElementById("market-loading");
    const contentEl = document.getElementById("market-content");
    const errorEl   = document.getElementById("market-error");

    let stats;
    try {
      const resp = await fetch("/api/stats");
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      stats = await resp.json();
    } catch (err) {
      loadingEl.style.display = "none";
      errorEl.textContent = "Could not load market data: " + err.message;
      errorEl.style.display = "block";
      return;
    }

    // -- summary cards --
    document.getElementById("stat-total").textContent   = stats.total.toLocaleString();
    document.getElementById("stat-latest").textContent  = stats.latest_listed_at ? stats.latest_listed_at.slice(0, 7) : "-";
    document.getElementById("stat-median").textContent  = fmtLKR(stats.price_median);
    document.getElementById("stat-range").textContent   =
      fmtLKR(stats.price_min) + " - " + fmtLKR(stats.price_max);

    if (stats.unknown_gpu_count > 0) {
      const badge = document.getElementById("market-unknown-badge");
      if (badge) badge.textContent = stats.unknown_gpu_count + " without identified GPU";
    }

    loadingEl.style.display = "none";
    contentEl.style.display = "block";

    // -- 1. Condition donut --
    const condRaw    = stats.condition_counts;
    const condLabels = Object.keys(condRaw).map(capFirst);
    const condVals   = Object.values(condRaw);
    Plotly.newPlot("mkt-cond", [{
      labels: condLabels,
      values: condVals,
      type:   "pie",
      hole:   0.52,
      marker: { colors: Object.keys(condRaw).map(condColor) },
      textinfo: "label+percent",
      hovertemplate: "<b>%{label}</b><br>%{value} listings<extra></extra>",
    }], {
      ...BASE_LAYOUT,
      title: { text: "Condition breakdown", font: { size: 13 } },
      margin: { t: 35, r: 10, b: 10, l: 10 },
      legend: { orientation: "h", y: -0.1 },
      showlegend: false,
    }, CFG);

    // -- 2. RAM distribution --
    const ramLabels = Object.keys(stats.ram_distribution);
    const ramCounts = Object.values(stats.ram_distribution);
    Plotly.newPlot("mkt-ram", [{
      x: ramLabels,
      y: ramCounts,
      type: "bar",
      marker: { color: C.navy },
      hovertemplate: "<b>%{x}</b><br>%{y} listings<extra></extra>",
    }], {
      ...BASE_LAYOUT,
      title: { text: "RAM distribution", font: { size: 13 } },
      xaxis: { title: { text: "RAM", standoff: 8 }, fixedrange: true },
      yaxis: { title: { text: "Listings", standoff: 8 }, fixedrange: true },
      margin: { t: 35, r: 15, b: 55, l: 55 },
    }, CFG);

    // -- 3. Listings by year --
    const yearLabels = Object.keys(stats.year_counts);
    const yearCounts = Object.values(stats.year_counts);
    Plotly.newPlot("mkt-year", [{
      x: yearLabels,
      y: yearCounts,
      type: "bar",
      marker: { color: C.teal },
      hovertemplate: "<b>%{x}</b><br>%{y} listings<extra></extra>",
    }], {
      ...BASE_LAYOUT,
      title: { text: "Listings by year listed", font: { size: 13 } },
      xaxis: { title: { text: "Year", standoff: 8 }, type: "category", fixedrange: true },
      yaxis: { title: { text: "Listings", standoff: 8 }, fixedrange: true },
      margin: { t: 35, r: 15, b: 55, l: 55 },
    }, CFG);

    // -- 4. Median price by condition --
    const cpConds  = Object.keys(stats.condition_median_prices);
    const cpPrices = Object.values(stats.condition_median_prices);
    Plotly.newPlot("mkt-cond-price", [{
      x: cpConds.map(capFirst),
      y: cpPrices,
      type: "bar",
      marker: { color: cpConds.map(condColor) },
      hovertemplate: "<b>%{x}</b><br>Median: LKR %{y:,.0f}<extra></extra>",
    }], {
      ...BASE_LAYOUT,
      title: { text: "Median price by condition (LKR)", font: { size: 13 } },
      xaxis: { title: { text: "Condition", standoff: 8 }, fixedrange: true },
      yaxis: { title: { text: "Price (LKR)", standoff: 8 }, fixedrange: true },
      margin: { t: 35, r: 15, b: 55, l: 80 },
    }, CFG);

    // -- 5 & 6. GPU tier charts (horizontal bars, reversed for bottom-up display) --
    const gpuSorted = stats.gpu_tier_stats.slice().sort((a, b) => a.count - b.count);
    const gpuTiers  = gpuSorted.map(g => g.tier);
    const gpuCounts = gpuSorted.map(g => g.count);
    const gpuPrices = gpuSorted.map(g => g.median_price);
    const barH      = Math.max(260, gpuTiers.length * 30 + 80);

    Plotly.newPlot("mkt-gpu-count", [{
      y: gpuTiers,
      x: gpuCounts,
      type: "bar",
      orientation: "h",
      marker: { color: C.navy },
      hovertemplate: "<b>%{y}</b><br>%{x} listings<extra></extra>",
    }], {
      ...BASE_LAYOUT,
      title: { text: "GPU tier distribution (top 12)", font: { size: 13 } },
      xaxis: { title: { text: "Listings", standoff: 8 }, fixedrange: true },
      yaxis: { fixedrange: true },
      margin: { t: 35, r: 15, b: 55, l: 145 },
      height: barH,
    }, CFG);

    Plotly.newPlot("mkt-gpu-price", [{
      y: gpuTiers,
      x: gpuPrices,
      type: "bar",
      orientation: "h",
      marker: { color: C.red },
      hovertemplate: "<b>%{y}</b><br>Median: LKR %{x:,.0f}<extra></extra>",
    }], {
      ...BASE_LAYOUT,
      title: { text: "Median price by GPU tier (LKR)", font: { size: 13 } },
      xaxis: { title: { text: "Price (LKR)", standoff: 8 }, fixedrange: true },
      yaxis: { fixedrange: true },
      margin: { t: 35, r: 15, b: 55, l: 145 },
      height: barH,
    }, CFG);

    // -- GPU tier table --
    const tbody = document.getElementById("gpu-tier-body");
    tbody.innerHTML = "";
    stats.gpu_tier_stats.forEach(g => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${g.tier}</strong></td>
        <td>${g.count}</td>
        <td>${fmtLKR(g.median_price)}</td>
        <td>${fmtLKR(g.min_price)} &ndash; ${fmtLKR(g.max_price)}</td>`;
      tbody.appendChild(tr);
    });

    // -- storage type table --
    const storTbody = document.getElementById("stor-type-body");
    if (storTbody) {
      storTbody.innerHTML = "";
      const total = Object.values(stats.storage_type_counts).reduce((a, b) => a + b, 0);
      Object.entries(stats.storage_type_counts)
        .sort((a, b) => b[1] - a[1])
        .forEach(([type, count]) => {
          const tr = document.createElement("tr");
          const pct = total > 0 ? Math.round((count / total) * 100) : 0;
          tr.innerHTML = `<td><strong>${type}</strong></td><td>${count}</td><td>${pct}%</td>`;
          storTbody.appendChild(tr);
        });
    }
  }

  // Trigger refresh button
  const refreshBtn = document.getElementById("market-refresh-btn");
  if (refreshBtn) {
    refreshBtn.addEventListener("click", async () => {
      refreshBtn.disabled = true;
      await fetch("/api/stats?refresh=true");
      location.reload();
    });
  }

  loadStats();
})();
