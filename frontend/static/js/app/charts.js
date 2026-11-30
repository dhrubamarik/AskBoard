export function renderChart(containerId, chartSpec) {
  const el = document.getElementById(containerId);
  if (!el) return;

  if (chartSpec.type === "table") {
    renderTable(el, chartSpec);
    return;
  }

  const xIdx = chartSpec.columns.indexOf(chartSpec.x);
  const yIdx = chartSpec.columns.indexOf(chartSpec.y);

  if (xIdx === -1 || yIdx === -1) {
    renderTable(el, chartSpec);
    return;
  }

  const xData = chartSpec.rows.map(r => r[xIdx]);
  const yData = chartSpec.rows.map(r => r[yIdx]);

  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const textColor = isDark ? "#F1F5F9" : "#1B2230";
  const gridColor = isDark ? "#2C3136" : "#E1E4E8";
  const accentColor = "#0F5C6E";

  let trace = {};
  let layout = {
    margin: { t: 20, r: 20, b: 50, l: 60 },
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: { family: "Inter, sans-serif", color: textColor, size: 12 },
    xaxis: { gridcolor: gridColor, zerolinecolor: gridColor, automargin: true },
    yaxis: { gridcolor: gridColor, zerolinecolor: gridColor, automargin: true },
    autosize: true,
  };

  if (chartSpec.type === "line") {
    trace = { x: xData, y: yData, type: "scatter", mode: "lines+markers", line: { color: accentColor, width: 2 } };
  } else if (chartSpec.type === "bar") {
    trace = { x: xData, y: yData, type: "bar", marker: { color: accentColor } };
  } else if (chartSpec.type === "donut") {
    trace = { labels: xData, values: yData, type: "pie", hole: 0.5, marker: { colors: ["#0F5C6E", "#14738A", "#1E8FA8", "#30A8C4", "#56BDD6", "#86D2E5"] } };
  } else if (chartSpec.type === "scatter") {
    trace = { x: xData, y: yData, type: "scatter", mode: "markers", marker: { color: accentColor, size: 10 } };
  } else if (chartSpec.type === "kpi") {
    const val = chartSpec.rows[0][yIdx] || chartSpec.rows[0][0];
    el.innerHTML = `
      <div style="text-align: center; padding: 20px;">
        <div style="font-size: 14px; color: var(--text-muted); margin-bottom: 8px;">${chartSpec.x || chartSpec.columns[0]}</div>
        <div style="font-size: 32px; font-weight: 600; color: var(--text);">${val.toLocaleString()}</div>
      </div>
    `;
    return;
  }

  Plotly.newPlot(el, [trace], layout, { responsive: true, displayModeBar: false });
  
  // Trigger resize after rendering to ensure it spans the full width
  const resizeObserver = new ResizeObserver(() => {
    Plotly.Plots.resize(el);
  });
  resizeObserver.observe(el);
    // ... (after the standard trace is defined) ...

  if (chartSpec.type === "line" && window.lastForecast && window.lastForecast.last_actual_date) {
    // This is a simplified way to show the forecast. 
    // We will append the dotted line in Part 2 of this phase.
  }
}

function renderTable(el, chartSpec) {
  let html = `<div class="app-health-table-container"><table class="app-health-table"><thead><tr>`;
  chartSpec.columns.forEach(c => html += `<th>${c}</th>`);
  html += `</tr></thead><tbody>`;
  chartSpec.rows.forEach(row => {
    html += `<tr>`;
    row.forEach(cell => html += `<td>${cell !== null ? cell : ""}</td>`);
    html += `</tr>`;
  });
  html += `</tbody></table></div>`;
  el.innerHTML = html;
}