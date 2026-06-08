function renderCharts(data, chartData) {
  const chartsDiv = document.getElementById("charts");
  if (!chartsDiv) return;
  chartsDiv.innerHTML = "";
  chartsDiv.style.display = "block";

  // Price distribution histogram + target marker
  const distDiv = document.createElement("div");
  distDiv.id = "chart-dist";
  chartsDiv.appendChild(distDiv);

  const dist = chartData.price_distribution;
  Plotly.newPlot("chart-dist", [
    {
      x: dist.comparable_prices,
      type: "histogram",
      name: "Comparables",
      marker: { color: "#16213e" },
      opacity: 0.7,
    },
    {
      x: dist.target_prices,
      y: [0],
      type: "scatter",
      mode: "markers",
      name: "Your listing",
      marker: { color: "#e94560", size: 14, symbol: "diamond" },
    },
  ], {
    title: "Price Distribution (LKR)",
    xaxis: { title: "Price (LKR)" },
    yaxis: { title: "Count" },
    shapes: [
      { type: "line", x0: dist.median, x1: dist.median, y0: 0, y1: 1, yref: "paper", line: { color: "#2e7d32", dash: "dash" } },
      { type: "rect", x0: dist.low_band, x1: dist.high_band, y0: 0, y1: 1, yref: "paper", fillcolor: "#a5d6a7", opacity: 0.2, line: { width: 0 } },
    ],
    margin: { t: 40 },
  }, { responsive: true });

  // Box plot with target marker
  const boxDiv = document.createElement("div");
  boxDiv.id = "chart-box";
  chartsDiv.appendChild(boxDiv);

  const box = chartData.box_plot;
  Plotly.newPlot("chart-box", [
    {
      y: box.prices,
      type: "box",
      name: "Comparables",
      marker: { color: "#16213e" },
      boxpoints: "all",
      jitter: 0.3,
      pointpos: -1.5,
    },
    {
      y: [box.target_price],
      type: "scatter",
      mode: "markers",
      name: "Your listing",
      marker: { color: "#e94560", size: 14, symbol: "diamond" },
    },
    {
      y: [box.recommended_price],
      type: "scatter",
      mode: "markers",
      name: "Recommended",
      marker: { color: "#2e7d32", size: 12, symbol: "star" },
    },
  ], {
    title: "Market Price Range (LKR)",
    yaxis: { title: "Price (LKR)" },
    margin: { t: 40 },
  }, { responsive: true });
}
