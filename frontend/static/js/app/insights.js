(function () {
  "use strict";

  const MAX_ANOMALIES = 5;
  const MAX_RECOMMENDATIONS = 4;
  const FALLBACK_ACCENT = "#0f766e";

  function isObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function addRoot(out, value) {
    if (isObject(value) && out.indexOf(value) === -1) {
      out.push(value);
    }
  }

  function roots(payload) {
    const out = [];
    addRoot(out, payload);
    if (isObject(payload)) {
      addRoot(out, payload.dashboard);
      addRoot(out, payload.result);
      addRoot(out, payload.data);
      addRoot(out, payload.insights);
      if (isObject(payload.dashboard)) {
        addRoot(out, payload.dashboard.insights);
      }
    }
    return out;
  }

  function section(payload, keys) {
    const rootList = roots(payload);
    for (let i = 0; i < keys.length; i += 1) {
      for (let j = 0; j < rootList.length; j += 1) {
        const root = rootList[j];
        if (root[keys[i]] !== undefined && root[keys[i]] !== null) {
          return root[keys[i]];
        }
      }
    }
    return null;
  }

  function asList(value) {
    if (Array.isArray(value)) return value;
    if (isObject(value)) {
      if (Array.isArray(value.items)) return value.items;
      if (Array.isArray(value.data)) return value.data;
      if (Array.isArray(value.results)) return value.results;
      if (Array.isArray(value.anomalies)) return value.anomalies;
    }
    return [];
  }

  function firstValue() {
    for (let i = 0; i < arguments.length; i += 1) {
      const value = arguments[i];
      if (value !== undefined && value !== null && value !== "") return value;
    }
    return null;
  }

  function toNumber(value) {
    if (typeof value === "number") {
      return Number.isFinite(value) ? value : null;
    }
    if (typeof value === "string" && value.trim() !== "") {
      const parsed = Number(value);
      return Number.isFinite(parsed) ? parsed : null;
    }
    return null;
  }

  function capitalize(value) {
    const textValue = String(value);
    if (!textValue) return textValue;
    return textValue.charAt(0).toUpperCase() + textValue.slice(1);
  }

  const numberFormat = new Intl.NumberFormat(undefined, {
    maximumFractionDigits: 2
  });

  function fmt(value) {
    const numeric = toNumber(value);
    if (numeric === null) {
      return value === null || value === undefined ? "" : String(value);
    }
    return numberFormat.format(numeric);
  }

  function fmtWithUnit(value, unit) {
    const rendered = fmt(value);
    if (!rendered) return rendered;
    if (!unit) return rendered;
    if (unit === "%") {
      return rendered.indexOf("%") !== -1 ? rendered : rendered + "%";
    }
    if (unit === "$") {
      return rendered.charAt(0) === "$" ? rendered : "$" + rendered;
    }
    return rendered + " " + unit;
  }

  function fmtSigned(value, unit) {
    const numeric = toNumber(value);
    if (numeric === null) return fmtWithUnit(value, unit);
    const sign = numeric > 0 ? "+" : numeric < 0 ? "-" : "";
    return sign + fmtWithUnit(Math.abs(numeric), unit);
  }

  function formatPeriod(value) {
    if (value === null || value === undefined) return "";
    const text = String(value).trim();
    if (!text) return "";

    const match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(text);
    if (!match) return text;

    const months = [
      "Jan", "Feb", "Mar", "Apr", "May", "Jun",
      "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
    ];
    const year = match[1];
    const month = months[Number(match[2]) - 1] || match[2];
    const day = Number(match[3]);
    const hour = match[4];
    const minute = match[5];

    const hasTime = hour !== undefined && (hour !== "00" || (minute && minute !== "00"));
    if (hasTime) return day + " " + month + " " + year + " " + hour + ":" + minute;
    if (day === 1) return month + " " + year;
    return day + " " + month + " " + year;
  }

  function severityLabel(score) {
    const numeric = toNumber(score);
    if (numeric === null) return null;
    if (numeric >= 6) return "High";
    if (numeric >= 4) return "Medium";
    return "Low";
  }

  function css(element, names, fallback) {
    const styles = getComputedStyle(element || document.documentElement);
    for (let i = 0; i < names.length; i += 1) {
      const value = styles.getPropertyValue(names[i]).trim();
      if (value) return value;
    }
    return fallback;
  }

  function accentColor(element) {
    return css(element, ["--ab-accent", "--accent"], FALLBACK_ACCENT);
  }
  function borderColor(element) {
    return css(element, ["--ab-border", "--border", "--line"], "#d7dce2");
  }
  function textColor(element) {
    return css(element, ["--ab-text", "--text", "--ink"], "#1b1f24");
  }
  function mutedColor(element) {
    return css(element, ["--ab-muted", "--text-muted", "--muted"], "#667085");
  }

  function el(tag, className, textValue) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (textValue !== undefined && textValue !== null) {
      node.textContent = String(textValue);
    }
    return node;
  }

  function metricRow(label, value) {
    const row = el("div", "ab-metric-row");
    row.appendChild(el("span", "ab-metric-label", label));
    row.appendChild(el("span", "ab-metric-value", value));
    return row;
  }

  function rgba(color, alpha) {
    const value = String(color || "").trim();
    if (value.charAt(0) === "#") {
      let hex = value.slice(1);
      if (hex.length === 3) {
        hex = hex.charAt(0) + hex.charAt(0) +
          hex.charAt(1) + hex.charAt(1) +
          hex.charAt(2) + hex.charAt(2);
      }
      if (hex.length === 8) hex = hex.slice(0, 6);
      if (hex.length === 6) {
        const r = parseInt(hex.slice(0, 2), 16);
        const g = parseInt(hex.slice(2, 4), 16);
        const b = parseInt(hex.slice(4, 6), 16);
        if ([r, g, b].every(Number.isFinite)) {
          return "rgba(" + r + ", " + g + ", " + b + ", " + alpha + ")";
        }
      }
    }
    if (value.indexOf("rgb(") === 0) {
      return value.replace("rgb(", "rgba(").replace(")", ", " + alpha + ")");
    }
    if (value.indexOf("rgba(") === 0) {
      return value.replace(/,\s*[\d.]+\)$/, ", " + alpha + ")");
    }
    return "rgba(15, 118, 110, " + alpha + ")";
  }

  function anomalyItems(payload) {
    const raw = section(payload, [
      "anomalies", "anomaly_cards", "anomalyCards", "anomaly"
    ]);
    const items = asList(raw).slice(0, MAX_ANOMALIES);
    const result = [];
    for (let i = 0; i < items.length; i += 1) {
      const item = items[i];
      if (!isObject(item)) continue;
      const period = firstValue(item.period, item.date, item.label, item.x, item.timestamp);
      const actual = firstValue(item.actual, item.value, item.metric_value, item.y);
      const expected = firstValue(item.expected, item.baseline, item.expected_value, item.median);
      const delta = firstValue(item.delta, item.deviation, item.change, item.difference);
      const score = firstValue(item.score, item.z_score, item.mad_score, item.severity_score);
      const unit = firstValue(item.unit, item.value_unit);
      const direction = firstValue(item.direction, item.kind, item.type);
      const metric = firstValue(item.metric, item.column, item.measure, item.field);
      if (period === null && actual === null) continue;
      result.push({
        period, actual, expected, delta, score, unit, direction, metric
      });
    }
    return result;
  }

  function anomalyCard(item) {
    const card = el("article", "ab-card ab-anomaly-card");
    const hasDirection = item.direction !== null;
    const hasMetric = item.metric !== null;

    let title = "Anomaly";
    if (hasDirection) {
      title = capitalize(item.direction);
      if (hasMetric) title += ": " + String(item.metric);
    } else if (hasMetric) {
      title = String(item.metric);
    }

    card.appendChild(el("div", "ab-card-kicker", "Anomaly"));
    card.appendChild(el("h4", "ab-card-title", title));

    if (item.period !== null) {
      card.appendChild(el("p", "ab-card-subtitle", formatPeriod(item.period)));
    }
    if (item.actual !== null) {
      card.appendChild(metricRow("Actual", fmtWithUnit(item.actual, item.unit)));
    }
    if (item.expected !== null) {
      card.appendChild(metricRow("Expected", fmtWithUnit(item.expected, item.unit)));
    }
    if (item.delta !== null) {
      card.appendChild(metricRow("Difference", fmtSigned(item.delta, item.unit)));
    }
    if (item.score !== null) {
      const severity = severityLabel(item.score);
      if (severity) card.appendChild(metricRow("Severity", severity));
    }
    return card;
  }

  function metricLabel(payload) {
    const charts = section(payload, ["charts"]);
    if (Array.isArray(charts) && charts.length) {
      const first = charts[0];
      const label = firstValue(first.y_label, first.y);
      if (label) return capitalize(String(label).replace(/_/g, " ").trim());
    }
    return null;
  }

  function forecastData(payload) {
    const raw = section(payload, ["forecast", "projection", "predictions", "prediction"]);
    if (!raw) return null;

    const pointSources = [];
    if (Array.isArray(raw)) pointSources.push(raw);
    if (isObject(raw)) {
      pointSources.push(raw.points, raw.periods, raw.items, raw.values, raw.forecast);
    }

    let points = [];
    for (let i = 0; i < pointSources.length; i += 1) {
      const source = pointSources[i];
      if (Array.isArray(source) && source.length && isObject(source[0])) {
        points = source;
        break;
      }
    }

    let labels = null;
    let values = null;
    let lower = null;
    let upper = null;

    if (points.length) {
      labels = points.map(function (p) {
        return firstValue(p.date, p.period, p.label, p.x, p.ds);
      });
      values = points.map(function (p) {
        return firstValue(p.value, p.y, p.mean, p.forecast, p.prediction, p.yhat);
      });
      lower = points.map(function (p) {
        return firstValue(p.lower, p.lower_bound, p.yhat_lower, p.lo, p.lower_value);
      });
      upper = points.map(function (p) {
        return firstValue(p.upper, p.upper_bound, p.yhat_upper, p.hi, p.upper_value);
      });
    } else if (isObject(raw)) {
      labels = firstValue(raw.dates, raw.labels, raw.x);
      values = firstValue(raw.values, raw.y, raw.mean, raw.forecast_values, raw.prediction, raw.forecast);
      lower = firstValue(raw.lower, raw.lower_bound, raw.lower_values, raw.yhat_lower, raw.lo);
      upper = firstValue(raw.upper, raw.upper_bound, raw.upper_values, raw.yhat_upper, raw.hi);
    }

    if (!Array.isArray(labels) || !Array.isArray(values)) return null;
    if (labels.length !== values.length) return null;

    const x = labels.map(function (v) { return v === null || v === undefined ? "" : String(v); });
    const y = values.map(function (v) { return toNumber(v); });

    if (!y.some(function (v) { return v !== null; })) return null;
    if (!x.some(function (v) { return v; })) return null;

    let lo = null;
    let hi = null;

    if (
      Array.isArray(lower) && Array.isArray(upper) &&
      lower.length === y.length && upper.length === y.length
    ) {
      const lowerSeries = lower.map(function (v) { return toNumber(v); });
      const upperSeries = upper.map(function (v) { return toNumber(v); });
      const hasBand = lowerSeries.some(function (v, i) {
        return v !== null && upperSeries[i] !== null;
      });
      if (hasBand) {
        lo = lowerSeries.map(function (v) { return v === null ? null : Math.max(0, v); });
        hi = upperSeries;
      }
    }

    const fallbackNote = lo && hi
      ? "Dotted line is a forecast estimate. Shaded band is the estimate range."
      : "Dotted line is a forecast estimate.";

    const label = isObject(raw)
      ? firstValue(raw.label, raw.estimate_label, payload.forecast_label)
      : null;
    const note = isObject(raw) ? firstValue(raw.note) : null;

    return {
      x, y,
      lower: lo,
      upper: hi,
      label: label === null ? "Forecast (estimate)" : String(label),
      note: note === null ? fallbackNote : String(note)
    };
  }

    function explainerData(payload) {
    const raw = section(payload, [
      "explainer", "explanation", "explanations", "why",
      "why_did_it_change", "change_explainer", "waterfall"
    ]);
    if (!raw) return null;

    const rawObject = isObject(raw) ? raw : {};
    const candidates = isObject(raw)
      ? [
          raw.contributors, raw.steps, raw.drivers,
          raw.items, raw.breakdown, raw.waterfall
        ]
      : [raw];

    let contributorList = [];
    for (let i = 0; i < candidates.length; i += 1) {
      const list = asList(candidates[i]);
      if (list.length) { contributorList = list; break; }
    }

    const contributors = [];
    for (let i = 0; i < contributorList.length; i += 1) {
      const item = contributorList[i];
      if (!isObject(item)) continue;
      const label = firstValue(item.label, item.name, item.dimension, item.category, item.contributor, item.key);
      const delta = firstValue(item.delta, item.change, item.value, item.contribution, item.impact, item.effect);
      if (label === null || delta === null) continue;
      const numeric = toNumber(delta);
      if (numeric === null) continue;
      contributors.push({
        label: String(label),
        delta: numeric,
        unit: firstValue(item.unit, rawObject.unit),
        measure: firstValue(item.measure, "relative")
      });
    }
    if (!contributors.length) return null;

    return {
      contributors,
      baseline: firstValue(
        rawObject.baseline, rawObject.start,
        rawObject.starting_value, rawObject.start_value
      ),
      total: firstValue(
        rawObject.total_change, rawObject.change,
        rawObject.net_change, rawObject.total, rawObject.delta
      ),
      endValue: firstValue(rawObject.end_value, rawObject.final_value),
      startLabel: firstValue(rawObject.start_label, "Start"),
      endLabel: firstValue(rawObject.end_label, "Total"),
      unit: firstValue(rawObject.unit, rawObject.value_unit),
      title: String(firstValue(rawObject.title, "Why did it change")),
      note: firstValue(rawObject.note)
    };
  }

  function recommendationItems(payload) {
    const raw = section(payload, [
      "recommendations", "recommended_actions", "recommendation_cards", "actions", "next_steps"
    ]);
    const items = asList(raw).slice(0, MAX_RECOMMENDATIONS);
    const result = [];
    for (let i = 0; i < items.length; i += 1) {
      const item = items[i];
      if (typeof item === "string") {
        result.push({ title: item, detail: "", question: "", priority: "" });
        continue;
      }
      if (!isObject(item)) continue;
      const title = firstValue(item.title, item.recommendation, item.action, item.text, item.name);
      const detail = firstValue(item.reason, item.rationale, item.why, item.description, item.detail);
      const question = firstValue(item.question, item.prompt, item.follow_up, item.query);
      const priority = firstValue(item.priority, item.impact, item.confidence);
      if (title === null && detail === null) continue;
      result.push({
        title: title === null ? "Recommended action" : String(title),
        detail: detail === null ? "" : String(detail),
        question: question === null ? "" : String(question),
        priority: priority === null ? "" : String(priority)
      });
    }
    return result;
  }

  function sectionBlock(title, meta) {
    const sectionEl = el("section", "ab-section");
    const head = el("div", "ab-section-head");
    head.appendChild(el("h3", "ab-section-title", title));
    if (meta) head.appendChild(el("span", "ab-section-meta", meta));
    sectionEl.appendChild(head);
    return sectionEl;
  }

  function renderAnomalies(items) {
    const sectionEl = sectionBlock("Anomalies");
    const grid = el("div", "ab-grid");
    for (let i = 0; i < items.length; i += 1) {
      grid.appendChild(anomalyCard(items[i]));
    }
    sectionEl.appendChild(grid);
    return sectionEl;
  }

  function renderWaterfallChart(container, explainer) {
    const labels = [];
    const values = [];
    const measures = [];
    const texts = [];

    if (explainer.baseline !== null) {
      const baselineValue = toNumber(explainer.baseline);
      if (baselineValue !== null) {
        labels.push(explainer.startLabel || "Start");
        values.push(baselineValue);
        measures.push("absolute");
        texts.push(fmtWithUnit(baselineValue, explainer.unit));
      }
    }

    for (let i = 0; i < explainer.contributors.length; i += 1) {
      const item = explainer.contributors[i];
      labels.push(item.label);
      values.push(item.delta);
      measures.push(
        item.measure === "absolute" || item.measure === "total" ? item.measure : "relative"
      );
      texts.push(fmtSigned(item.delta, item.unit || explainer.unit));
    }

    if (explainer.endValue !== null) {
      const endValue = toNumber(explainer.endValue);
      if (endValue !== null) {
        labels.push(explainer.endLabel || "Total");
        values.push(endValue);
        measures.push("total");
        texts.push(fmtWithUnit(endValue, explainer.unit));
      }
    } 
    if (!labels.length) return;

    if (!window.Plotly) {
      const list = el("div", "ab-metric-list");
      for (let i = 0; i < explainer.contributors.length; i += 1) {
        const item = explainer.contributors[i];
        list.appendChild(
          metricRow(item.label, fmtSigned(item.delta, item.unit || explainer.unit))
        );
      }
      container.appendChild(list);
      return;
    }

    const accent = accentColor(container);
    const muted = mutedColor(container);
    const text = textColor(container);
    const line = borderColor(container);
    const fontFamily = css(container, ["--font-family", "--font-sans"], "");

    const trace = {
      type: "waterfall",
      orientation: "v",
      measure: measures,
      x: labels,
      y: values,
      text: texts,
      textposition: "outside",
      textinfo: "text",
      connector: { line: { color: line, width: 1 } },
      increasing: { marker: { color: accent, line: { color: accent, width: 1 } } },
      decreasing: { marker: { color: muted, line: { color: muted, width: 1 } } },
      totals: { marker: { color: text, line: { color: line, width: 1 } } },
      hovertemplate: "%{x}<br>%{text}<extra></extra>"
    };

    const font = { size: 12, color: text };
    if (fontFamily) font.family = fontFamily;

        const layout = {
      margin: { l: 64, r: 12, t: 24, b: 88 },
      height: 300,
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font,
      xaxis: {
        tickangle: -25,
        automargin: true,
        color: muted,
        gridcolor: "rgba(0,0,0,0)",
        zeroline: false
      },
      yaxis: {
        automargin: true,
        zeroline: true,
        zerolinecolor: line,
        gridcolor: line,
        color: muted,
        tickfont: { size: 11 }
      },
      showlegend: false,
      hoverlabel: {
        font: { color: text },
        bgcolor: css(container, ["--ab-surface", "--panel", "--surface"], "#ffffff"),
        bordercolor: line
      }
    };

    try {
      const result = window.Plotly.newPlot(
        container, [trace], layout, { responsive: true, displayModeBar: false }
      );
      if (result && typeof result.catch === "function") {
        result.catch(function () { container.textContent = "Chart unavailable."; });
      }
    } catch (error) {
      container.textContent = "Chart unavailable.";
    }
  }

  function renderWaterfallSection(explainer) {
    const meta = explainer.total !== null
      ? "Net change " + fmtSigned(explainer.total, explainer.unit)
      : "";
    const sectionEl = sectionBlock(explainer.title || "Why did it change", meta);
    const chart = el("div", "ab-waterfall");
    sectionEl.appendChild(chart);
    if (explainer.note) sectionEl.appendChild(el("p", "ab-note", explainer.note));
    requestAnimationFrame(function () {
      renderWaterfallChart(chart, explainer);
    });
    return sectionEl;
  }

  function renderRecommendations(items) {
    const sectionEl = sectionBlock("Recommended actions");
    const grid = el("div", "ab-rec-grid");
    for (let i = 0; i < items.length; i += 1) {
      const item = items[i];
      const card = el("article", "ab-card ab-rec-card");
      card.appendChild(
        el("div", "ab-card-kicker", item.priority ? "Priority: " + item.priority : "Action")
      );
      card.appendChild(el("h4", "ab-card-title", item.title));
      if (item.detail) card.appendChild(el("p", "ab-card-detail", item.detail));
      if (item.question) {
        const button = el("button", "ab-rec-action", "Ask about this");
        button.type = "button";
        button.setAttribute("data-ab-question", item.question);
        card.appendChild(button);
      }
      grid.appendChild(card);
    }
    sectionEl.appendChild(grid);
    return sectionEl;
  }

  function findMainChart(messageEl) {
    const charts = messageEl.querySelectorAll(".js-plotly-plot");
    for (let i = 0; i < charts.length; i += 1) {
      const chart = charts[i];
      if (!chart.closest(".ab-insights")) return chart;
    }
    return null;
  }

  function ensureForecastCaption(chartEl, forecast) {
    const text = forecast.note || "Dotted line is a forecast estimate.";
    const next = chartEl.nextElementSibling;
    if (next && next.classList && next.classList.contains("ab-forecast-note")) {
      next.textContent = text;
      return;
    }
    const note = el("p", "ab-note ab-forecast-note", text);
    chartEl.insertAdjacentElement("afterend", note);
  }

  function attachForecast(chartEl, forecast, metricName) {
    if (!chartEl || !forecast || !window.Plotly) return false;
    if (
      chartEl.dataset.abForecast === "1" ||
      chartEl.dataset.abForecast === "pending"
    ) {
      return true;
    }

    const plotData = chartEl.data || chartEl._fullData || [];
    if (!plotData.length) return false;

    const hasTimeline = plotData.some(function (trace) {
      if (!trace) return false;
      const type = String(trace.type || "").toLowerCase();
      const mode = String(trace.mode || "").toLowerCase();
      return (
        type === "scatter" || type === "scattergl" || type === "bar" ||
        mode.indexOf("lines") !== -1
      );
    });
    if (!hasTimeline) return true;

    chartEl.dataset.abForecast = "pending";

    try {
      const firstTrace = plotData[0];
      const name = metricName || "Actual";
      if (firstTrace && !firstTrace.name) {
        const renameResult = window.Plotly.restyle(chartEl, { name }, [0]);
        if (renameResult && typeof renameResult.catch === "function") {
          renameResult.catch(function () {});
        }
      }
    } catch (error) {}

    const accent = accentColor(chartEl);
    const traces = [];

    if (forecast.lower && forecast.upper) {
      traces.push({
        type: "scatter", mode: "lines",
        x: forecast.x, y: forecast.upper,
        line: { width: 0, color: "rgba(0,0,0,0)" },
        hoverinfo: "skip", showlegend: false
      });
      traces.push({
        type: "scatter", mode: "lines",
        x: forecast.x, y: forecast.lower,
        line: { width: 0, color: "rgba(0,0,0,0)" },
        fill: "tonexty",
        fillcolor: rgba(accent, 0.14),
        hoverinfo: "skip", showlegend: false
      });
    }

    traces.push({
      type: "scatter", mode: "lines",
      x: forecast.x, y: forecast.y,
      name: forecast.label,
      line: { color: accent, width: 2, dash: "dot" },
      hovertemplate: "%{x}<br>Estimate: %{y}<extra></extra>"
    });

    function done() {
      chartEl.dataset.abForecast = "1";
      ensureForecastCaption(chartEl, forecast);
      try {
        const relayoutResult = window.Plotly.relayout(chartEl, {
          "xaxis.autorange": true,
          "yaxis.autorange": true
        });
        if (relayoutResult && typeof relayoutResult.catch === "function") {
          relayoutResult.catch(function () {});
        }
      } catch (error) {}
    }

    try {
      const addResult = window.Plotly.addTraces(chartEl, traces);
      if (addResult && typeof addResult.then === "function") {
        addResult.then(done).catch(function () {
          chartEl.dataset.abForecast = "";
        });
      } else {
        done();
      }
    } catch (error) {
      chartEl.dataset.abForecast = "";
    }
    return true;
  }

  function waitForChart(messageEl, forecast, metricName) {
    let attempts = 0;
    function attempt() {
      const chartEl = findMainChart(messageEl);
      if (chartEl && window.Plotly) {
        if (attachForecast(chartEl, forecast, metricName) !== false) return;
      }
      attempts += 1;
      if (attempts < 60) window.setTimeout(attempt, 50);
    }
    attempt();
  }

  function waitForChartNote(messageEl, noteText) {
    let attempts = 0;
    function attempt() {
      const chartEl = findMainChart(messageEl);
      if (chartEl) {
        ensureForecastCaption(chartEl, { note: noteText });
        return;
      }
      attempts += 1;
      if (attempts < 60) window.setTimeout(attempt, 50);
    }
    attempt();
  }

  function render(messageEl, payload) {
    if (!messageEl || !payload) return;

    const forecast = forecastData(payload);
    const forecastNote = section(payload, ["forecast_note", "forecastNote", "forecastMessage"]);
    const metricName = metricLabel(payload);

    if (messageEl.querySelector(".ab-insights")) {
      if (forecast) waitForChart(messageEl, forecast, metricName);
      else if (typeof forecastNote === "string" && forecastNote.trim()) {
        waitForChartNote(messageEl, forecastNote);
      }
      return;
    }

    const anomalies = anomalyItems(payload);
    const explainer = explainerData(payload);
    const recommendations = recommendationItems(payload);

    if (!anomalies.length && !explainer && !recommendations.length) {
      if (forecast) waitForChart(messageEl, forecast, metricName);
      else if (typeof forecastNote === "string" && forecastNote.trim()) {
        waitForChartNote(messageEl, forecastNote);
      }
      return;
    }

    const root = el("div", "ab-insights");

    if (anomalies.length) root.appendChild(renderAnomalies(anomalies));
    if (explainer) root.appendChild(renderWaterfallSection(explainer));
    if (recommendations.length) root.appendChild(renderRecommendations(recommendations));

    const suggestionAnchor = messageEl.querySelector(".app-chat-suggestions");
    if (suggestionAnchor) {
      messageEl.insertBefore(root, suggestionAnchor);
    } else {
      messageEl.appendChild(root);
    }

    if (forecast) waitForChart(messageEl, forecast, metricName);
    else if (typeof forecastNote === "string" && forecastNote.trim()) {
      waitForChartNote(messageEl, forecastNote);
    }
  }

  if (!window.__askboardInsightsAskBound) {
    window.__askboardInsightsAskBound = true;

    document.addEventListener("click", function (event) {
      const trigger = event.target.closest
        ? event.target.closest("[data-ab-question]")
        : null;
      if (!trigger) return;

      const question = trigger.getAttribute("data-ab-question");
      const input = document.querySelector(
        'textarea[name="question"], input[name="question"], #question, #app-question, ' +
        '.app-chat-input textarea, .app-chat-input input, textarea'
      );
      if (!input || !question) return;

      input.value = question;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();

      const form = input.closest("form");
      if (form) {
        form.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
      }
    });
  }

  window.AskBoardInsights = {
    render,
    attachForecast
  };
})();