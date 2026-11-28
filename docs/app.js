/* Rwanda Malaria Explorer
   Data: window.RWANDA_DATA (built by `python -m src.export_web`).
   Every view is redrawn from one `state` object, so each control simply updates state and calls render(). */
(function () {
  "use strict";

  const D = window.RWANDA_DATA;
  if (!D || typeof d3 === "undefined") {
    document.querySelector(".page").insertAdjacentHTML("afterbegin",
      '<p style="color:#dc3c3d"><strong>Could not load the data or the chart library.</strong> Check your connection and reload.</p>');
    return;
  }

  const YEARS = D.years;
  const FIRST = YEARS[0];
  const BASE_YEAR = 2011;
  const SURGE = [2012, 2017];
  const idx = (year) => year - FIRST;
  const fmt0 = d3.format(",.0f");
  const fmt1 = d3.format(",.1f");
  const fmtSigned0 = d3.format("+,.0f");
  const fmtSigned1 = d3.format("+.1f");
  const fmtSigned2 = d3.format("+.2f");

  const state = {
    year: 2017,
    metric: "incidence",   // incidence | change | rain | temp
    colorScale: "fixed",   // fixed | yearly
    axis: "linear",        // linear | log
    district: "Gisagara",
    series: { who_estimated: true, who_confirmed: true, map: true },
    playing: false,
    sort: { key: "incidence", dir: -1 },
  };

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const SERIES = [
    { key: "who_estimated", label: "WHO estimated incidence", color: () => css("--who-series") },
    { key: "who_confirmed", label: "WHO reported confirmed cases", color: () => css("--confirmed-series") },
    { key: "map", label: "MAP model estimate", color: () => css("--map-series") },
  ];

  // ---------------------------------------------------------------------------
  // Values the map can show
  // ---------------------------------------------------------------------------
  const METRICS = {
    incidence: {
      title: "MAP model incidence",
      unit: "cases per 1,000",
      value: (s, i) => s.incidence[i],
      format: (v) => `${fmt1(v)} per 1,000`,
    },
    change: {
      title: `Change in MAP incidence since ${BASE_YEAR}`,
      unit: "%",
      value: (s, i) => {
        const base = s.incidence[idx(BASE_YEAR)];
        return base ? 100 * (s.incidence[i] / base - 1) : null;
      },
      format: (v) => `${fmtSigned0(v)}% vs ${BASE_YEAR}`,
    },
    rain: {
      title: "Rainfall vs the district's normal",
      unit: "standard deviations",
      value: (s, i) => s.rain_anomaly[i],
      format: (v) => `${fmtSigned1(v)} SD (${v >= 0 ? "wetter" : "drier"})`,
    },
    temp: {
      title: "Temperature vs the district's normal",
      unit: "standard deviations",
      value: (s, i) => s.t2m_anomaly[i],
      format: (v) => `${fmtSigned1(v)} SD (${v >= 0 ? "warmer" : "cooler"})`,
    },
  };

  const names = Object.keys(D.district_series);
  const allValues = (metric) => YEARS.flatMap((y) => names.map((n) => METRICS[metric].value(D.district_series[n], idx(y))))
    .filter((v) => v !== null && Number.isFinite(v));
  const yearValues = (metric, year) => names.map((n) => METRICS[metric].value(D.district_series[n], idx(year)))
    .filter((v) => v !== null && Number.isFinite(v));

  // Sequential (one hue) for magnitude; diverging (two hues, neutral middle) for above/below a reference.
  const blues = (t) => d3.interpolateBlues(0.08 + 0.9 * t);
  function colorScaleFor(metric, mode, year) {
    if (metric === "incidence") {
      const max = mode === "fixed" ? d3.max(allValues("incidence")) : d3.max(yearValues("incidence", year));
      return { kind: "sequential", scale: d3.scaleSequentialSqrt(blues).domain([0, max]), max };
    }
    const values = mode === "fixed" ? allValues(metric) : yearValues(metric, year);
    let limit;
    if (metric === "change") limit = mode === "fixed" ? 100 : Math.max(10, d3.max(values, Math.abs));
    else limit = mode === "fixed" ? 2.5 : Math.max(0.5, d3.max(values, Math.abs));
    // red = more malaria / drier / warmer, blue = less malaria / wetter / cooler
    const interp = metric === "rain" ? d3.interpolateRdBu : (t) => d3.interpolateRdBu(1 - t);
    return {
      kind: "diverging",
      scale: d3.scaleDiverging(interp).domain([-limit, 0, limit]).clamp(true),
      limit,
      lowLabel: { change: "fell", rain: "drier", temp: "cooler" }[metric],
      highLabel: { change: "rose", rain: "wetter", temp: "warmer" }[metric],
    };
  }

  // ---------------------------------------------------------------------------
  // Tooltip
  // ---------------------------------------------------------------------------
  const tooltip = document.getElementById("tooltip");
  function showTip(html, event) {
    tooltip.innerHTML = html;
    tooltip.hidden = false;
    const pad = 14;
    const { innerWidth: w, innerHeight: h } = window;
    const rect = tooltip.getBoundingClientRect();
    let x = event.clientX + pad;
    let y = event.clientY + pad;
    if (x + rect.width > w - 8) x = event.clientX - rect.width - pad;
    if (y + rect.height > h - 8) y = event.clientY - rect.height - pad;
    tooltip.style.left = `${Math.max(8, x)}px`;
    tooltip.style.top = `${Math.max(8, y)}px`;
  }
  const hideTip = () => { tooltip.hidden = true; };
  const row = (label, value, color) =>
    `<div class="row"><span>${color ? `<i class="key" style="background:${color}"></i>` : ""}${label}</span><span>${value}</span></div>`;

  // ---------------------------------------------------------------------------
  // Map
  // ---------------------------------------------------------------------------
  const mapEl = document.getElementById("map");
  function renderMap() {
    const width = mapEl.clientWidth;
    const height = mapEl.clientHeight;
    const metric = METRICS[state.metric];
    const i = idx(state.year);
    const cs = colorScaleFor(state.metric, state.colorScale, state.year);

    const projection = d3.geoMercator().fitExtent([[6, 6], [width - 6, height - 6]], D.districts);
    const path = d3.geoPath(projection);

    const svg = d3.select(mapEl).selectAll("svg").data([null]).join("svg")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .attr("aria-label", `${metric.title}, ${state.year}`);

    const defs = svg.selectAll("defs").data([null]).join("defs");
    defs.selectAll("pattern").data([null]).join("pattern")
      .attr("id", "hatch").attr("patternUnits", "userSpaceOnUse").attr("width", 6).attr("height", 6)
      .attr("patternTransform", "rotate(45)")
      .html(`<rect width="6" height="6" fill="${css("--bg")}"></rect><line x1="0" y1="0" x2="0" y2="6" stroke="${css("--axis")}" stroke-width="1.5"></line>`);

    svg.selectAll("path.district")
      .data(D.districts.features, (f) => f.properties.name)
      .join((enter) => enter.append("path")
        .attr("class", "district")
        .attr("tabindex", 0)
        .on("mousemove", (event, f) => showTip(mapTooltip(f.properties.name), event))
        .on("mouseleave", hideTip)
        .on("click", (event, f) => selectDistrict(f.properties.name))
        .on("keydown", (event, f) => {
          if (event.key === "Enter" || event.key === " ") { event.preventDefault(); selectDistrict(f.properties.name); }
        }))
      .attr("d", path)
      .attr("aria-label", (f) => {
        const v = metric.value(D.district_series[f.properties.name], i);
        return `${f.properties.name}: ${v === null ? "no value" : metric.format(v)}`;
      })
      .classed("selected", (f) => f.properties.name === state.district)
      .attr("fill", (f) => {
        const v = metric.value(D.district_series[f.properties.name], i);
        if (f.properties.name === "Burera" && state.metric !== "rain" && state.metric !== "temp") return "url(#hatch)";
        return v === null ? "url(#hatch)" : cs.scale(v);
      })
      .sort((a) => (a.properties.name === state.district ? 1 : -1)); // selected outline on top

    document.getElementById("map-title").textContent = `${metric.title}, ${state.year}`;
    document.getElementById("map-sub").textContent =
      state.colorScale === "fixed" ? "Colour scale is the same for every year." : `Colour scale fitted to ${state.year} only.`;
    renderLegend(cs);
  }

  function mapTooltip(name) {
    const s = D.district_series[name];
    const f = D.districts.features.find((d) => d.properties.name === name).properties;
    const i = idx(state.year);
    let html = `<strong>${name}</strong><div class="row"><span>${f.province} · ${fmt0(f.elevation_m)} m</span><span></span></div>`;
    if (name === "Burera") {
      html += row("MAP incidence", "0 (model: no stable transmission)");
    } else {
      html += row("MAP incidence", `${fmt1(s.incidence[i])} per 1,000`);
      html += row("95% range", `${fmt0(s.lci[i])}–${fmt0(s.uci[i])}`);
      const ch = METRICS.change.value(s, i);
      if (ch !== null) html += row(`vs ${BASE_YEAR}`, `${fmtSigned0(ch)}%`);
    }
    html += row("Rainfall", `${fmt0(s.rain_mm[i])} mm (${fmtSigned1(s.rain_anomaly[i])} SD)`);
    html += row("Temperature", `${fmt1(s.t2m[i])} °C (${fmtSigned1(s.t2m_anomaly[i])} SD)`);
    return html;
  }

  function renderLegend(cs) {
    const el = document.getElementById("legend");
    const width = Math.min(380, el.clientWidth || 380);
    const barH = 10;
    const svg = d3.select(el).selectAll("svg").data([null]).join("svg").attr("viewBox", `0 0 ${width} 58`);
    const gradId = "legend-gradient";
    const stops = d3.range(0, 1.0001, 0.05);
    const domain = cs.kind === "sequential" ? [0, cs.max] : [-cs.limit, cs.limit];
    const x = (cs.kind === "sequential" ? d3.scaleSqrt() : d3.scaleLinear()).domain(domain).range([0, width - 2]);
    svg.selectAll("defs").data([null]).join("defs")
      .selectAll("linearGradient").data([null]).join("linearGradient").attr("id", gradId)
      .selectAll("stop").data(stops).join("stop")
      .attr("offset", (t) => `${t * 100}%`)
      .attr("stop-color", (t) => cs.scale(x.invert(t * (width - 2))));
    svg.selectAll("rect.bar").data([null]).join("rect").attr("class", "bar")
      .attr("x", 1).attr("y", 4).attr("width", width - 2).attr("height", barH).attr("rx", 3).attr("fill", `url(#${gradId})`);

    let ticks;
    let tickFormat;
    if (cs.kind === "sequential") {
      ticks = x.ticks(5).filter((t) => t <= cs.max);
      tickFormat = fmt0;
    } else if (state.metric === "change") {
      ticks = [-cs.limit, 0, cs.limit];
      const capped = state.colorScale === "fixed";
      tickFormat = (t) => (t === 0 ? "0%" : `${capped ? (t < 0 ? "≤ " : "≥ ") : ""}${fmtSigned0(t)}%`);
    } else {
      ticks = [-cs.limit, 0, cs.limit];
      tickFormat = (t) => (t === 0 ? "normal" : `${fmtSigned1(t)} SD`);
    }
    svg.selectAll("g.axis").data([null]).join("g").attr("class", "axis")
      .attr("transform", `translate(1,${4 + barH})`)
      .call(d3.axisBottom(x).tickValues(ticks).tickFormat(tickFormat).tickSize(4))
      .call((g) => g.select(".domain").remove());
    const ends = cs.kind === "diverging" ? [cs.lowLabel, cs.highLabel] : ["", ""];
    svg.selectAll("text.end").data(ends).join("text").attr("class", "end chart-note")
      .attr("x", (d, k) => (k === 0 ? 1 : width - 1)).attr("y", 54)
      .attr("text-anchor", (d, k) => (k === 0 ? "start" : "end")).text((d) => d);
    svg.selectAll("text.unit").data([cs.kind === "sequential" ? "cases per 1,000 per year (square-root scale)" : ""])
      .join("text").attr("class", "unit chart-note").attr("x", 1).attr("y", 54).text((d) => d);
  }

  // ---------------------------------------------------------------------------
  // National chart: model vs reported
  // ---------------------------------------------------------------------------
  const natEl = document.getElementById("national");
  function renderNational() {
    const width = natEl.clientWidth;
    const height = natEl.clientHeight;
    const m = { top: 16, right: 52, bottom: 28, left: 46 };
    const x = d3.scaleLinear().domain([FIRST, YEARS[YEARS.length - 1]]).range([m.left, width - m.right]);
    const y = state.axis === "log"
      ? d3.scaleLog().domain([10, 1000]).range([height - m.bottom, m.top])
      : d3.scaleLinear().domain([0, 760]).range([height - m.bottom, m.top]);

    const svg = d3.select(natEl).selectAll("svg").data([null]).join("svg")
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img")
      .attr("aria-label", "National malaria incidence: WHO estimates versus MAP model, 2000 to 2025");

    svg.selectAll("rect.shade").data([SURGE]).join("rect").attr("class", "shade")
      .attr("x", (d) => x(d[0] - 0.5)).attr("width", (d) => x(d[1] + 0.5) - x(d[0] - 0.5))
      .attr("y", m.top).attr("height", height - m.top - m.bottom);
    svg.selectAll("text.shade-label").data([null]).join("text").attr("class", "shade-label chart-note")
      .attr("x", x(SURGE[0] - 0.5) + 4).attr("y", m.top + 12).attr("text-anchor", "start").text("WHO surge");

    const yTicks = state.axis === "log" ? [10, 20, 50, 100, 200, 500, 1000] : y.ticks(6);
    svg.selectAll("g.gridline").data([null]).join("g").attr("class", "gridline")
      .attr("transform", `translate(${m.left},0)`)
      .call(d3.axisLeft(y).tickValues(yTicks).tickSize(-(width - m.left - m.right)).tickFormat(""));
    svg.selectAll("g.y-axis").data([null]).join("g").attr("class", "axis y-axis")
      .attr("transform", `translate(${m.left},0)`)
      .call(d3.axisLeft(y).tickValues(yTicks).tickFormat(d3.format(",")).tickSize(0).tickPadding(8))
      .call((g) => g.select(".domain").remove());
    svg.selectAll("g.x-axis").data([null]).join("g").attr("class", "axis x-axis")
      .attr("transform", `translate(0,${height - m.bottom})`)
      .call(d3.axisBottom(x).ticks(width < 420 ? 4 : 6).tickFormat(d3.format("d")).tickSizeOuter(0));

    const visible = SERIES.filter((s) => state.series[s.key]);
    const line = (key) => d3.line()
      .defined((d, k) => D.national[key][k] !== null && D.national[key][k] > 0)
      .x((d, k) => x(YEARS[k]))
      .y((d, k) => y(Math.max(D.national[key][k], state.axis === "log" ? 10 : 0)));  // straight lines: yearly data
    svg.selectAll("path.line").data(visible, (s) => s.key).join("path").attr("class", "line")
      .attr("stroke", (s) => s.color())
      .attr("d", (s) => line(s.key)(YEARS));

    // Cursor for the selected year, with dots and value labels
    const i = idx(state.year);
    svg.selectAll("line.cursor").data([state.year]).join("line").attr("class", "cursor")
      .attr("x1", (d) => x(d)).attr("x2", (d) => x(d)).attr("y1", m.top).attr("y2", height - m.bottom);
    const points = visible.map((s) => ({ ...s, v: D.national[s.key][i] })).filter((p) => p.v !== null && p.v > 0);
    svg.selectAll("circle.dot").data(points, (p) => p.key).join("circle").attr("class", "dot")
      .attr("r", 5).attr("fill", (p) => p.color()).attr("cx", x(state.year)).attr("cy", (p) => y(p.v));
    const labelX = x(state.year) + (state.year > 2020 ? -8 : 8);
    const labels = dodge(points.map((p) => ({ ...p, y: y(p.v) })), 14);
    svg.selectAll("text.value-label").data(labels, (p) => p.key).join("text").attr("class", "value-label")
      .attr("x", labelX).attr("y", (p) => p.ly + 4)
      .attr("text-anchor", state.year > 2020 ? "end" : "start")
      .text((p) => fmt0(p.v));

    // Hover layer: crosshair + tooltip; click to jump to a year
    const hoverLine = svg.selectAll("line.hover-line").data([null]).join("line").attr("class", "hover-line")
      .attr("y1", m.top).attr("y2", height - m.bottom).style("display", "none");
    svg.selectAll("rect.overlay").data([null]).join("rect").attr("class", "overlay")
      .attr("x", m.left).attr("y", m.top).attr("width", width - m.left - m.right).attr("height", height - m.top - m.bottom)
      .attr("fill", "transparent").style("cursor", "pointer")
      .on("mousemove", (event) => {
        const year = Math.round(x.invert(d3.pointer(event)[0]));
        const k = idx(year);
        hoverLine.style("display", null).attr("x1", x(year)).attr("x2", x(year));
        let html = `<strong>${year}</strong>`;
        SERIES.forEach((s) => {
          const v = D.national[s.key][k];
          html += row(s.label, v === null ? "no data" : fmt1(v), s.color());
        });
        const ratio = gapRatio(k);
        if (ratio) html += row("WHO ÷ MAP", `${fmt1(ratio)}×`);
        showTip(html, event);
      })
      .on("mouseleave", () => { hoverLine.style("display", "none"); hideTip(); })
      .on("click", (event) => setYear(Math.round(x.invert(d3.pointer(event)[0]))));

    renderSeriesLegend();
  }

  // Nudge labels apart vertically so they don't overlap.
  function dodge(points, gap) {
    const sorted = [...points].sort((a, b) => a.y - b.y);
    sorted.forEach((p, k) => {
      p.ly = k === 0 ? p.y : Math.max(p.y, sorted[k - 1].ly + gap);
    });
    return sorted;
  }

  function renderSeriesLegend() {
    const el = d3.select("#national-legend");
    el.selectAll("button").data(SERIES, (s) => s.key).join((enter) => enter.append("button")
      .attr("type", "button")
      .on("click", (event, s) => {
        state.series[s.key] = !state.series[s.key];
        render();
      })
      .html((s) => `<span class="swatch"></span><span>${s.label}</span>`))
      .attr("aria-pressed", (s) => String(state.series[s.key]))
      .attr("title", "Click to show or hide")
      .select(".swatch").style("background", (s) => s.color());
  }

  // ---------------------------------------------------------------------------
  // District detail
  // ---------------------------------------------------------------------------
  function renderDistrict() {
    const name = state.district;
    const s = D.district_series[name];
    const f = D.districts.features.find((d) => d.properties.name === name).properties;
    document.getElementById("district-title").textContent = name;
    document.getElementById("district-sub").textContent =
      `${f.province} · elevation ${fmt0(f.elevation_m)} m (where people live)` +
      (name === "Burera" ? " · MAP estimates 0 in every year" : "");

    // Incidence with uncertainty band
    const el = document.getElementById("district-incidence");
    const width = el.clientWidth;
    const height = el.clientHeight;
    const m = { top: 12, right: 16, bottom: 26, left: 40 };
    const x = d3.scaleLinear().domain([FIRST, YEARS[YEARS.length - 1]]).range([m.left, width - m.right]);
    const y = d3.scaleLinear().domain([0, Math.max(20, d3.max(s.uci))]).nice().range([height - m.bottom, m.top]);
    const svg = d3.select(el).selectAll("svg").data([null]).join("svg").attr("viewBox", `0 0 ${width} ${height}`)
      .attr("role", "img").attr("aria-label", `MAP incidence in ${name}, 2000 to 2025, with 95% uncertainty band`);
    svg.selectAll("rect.shade").data([SURGE]).join("rect").attr("class", "shade")
      .attr("x", (d) => x(d[0] - 0.5)).attr("width", (d) => x(d[1] + 0.5) - x(d[0] - 0.5))
      .attr("y", m.top).attr("height", height - m.top - m.bottom);
    svg.selectAll("g.gridline").data([null]).join("g").attr("class", "gridline").attr("transform", `translate(${m.left},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(-(width - m.left - m.right)).tickFormat(""));
    svg.selectAll("g.y-axis").data([null]).join("g").attr("class", "axis y-axis").attr("transform", `translate(${m.left},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(0).tickPadding(6)).call((g) => g.select(".domain").remove());
    svg.selectAll("g.x-axis").data([null]).join("g").attr("class", "axis x-axis").attr("transform", `translate(0,${height - m.bottom})`)
      .call(d3.axisBottom(x).ticks(5).tickFormat(d3.format("d")).tickSizeOuter(0));
    svg.selectAll("path.band").data([null]).join("path").attr("class", "band").attr("fill", css("--band"))
      .attr("d", d3.area().x((d, k) => x(YEARS[k])).y0((d, k) => y(s.lci[k])).y1((d, k) => y(s.uci[k]))(YEARS));
    svg.selectAll("path.line").data([null]).join("path").attr("class", "line").attr("stroke", css("--map-series"))
      .attr("d", d3.line().x((d, k) => x(YEARS[k])).y((d, k) => y(s.incidence[k]))(YEARS));
    const i = idx(state.year);
    svg.selectAll("line.cursor").data([null]).join("line").attr("class", "cursor")
      .attr("x1", x(state.year)).attr("x2", x(state.year)).attr("y1", m.top).attr("y2", height - m.bottom);
    svg.selectAll("circle.dot").data([null]).join("circle").attr("class", "dot").attr("r", 5)
      .attr("fill", css("--map-series")).attr("cx", x(state.year)).attr("cy", y(s.incidence[i]));
    svg.selectAll("text.value-label").data([null]).join("text").attr("class", "value-label")
      .attr("x", x(state.year) + (state.year > 2020 ? -8 : 8)).attr("y", y(s.incidence[i]) - 8)
      .attr("text-anchor", state.year > 2020 ? "end" : "start")
      .text(`${fmt1(s.incidence[i])} (${fmt0(s.lci[i])}–${fmt0(s.uci[i])})`);
    addYearHover(svg, x, m, height, (k) => `<strong>${name}, ${YEARS[k]}</strong>` +
      row("MAP incidence", fmt1(s.incidence[k])) + row("95% range", `${fmt0(s.lci[k])}–${fmt0(s.uci[k])}`));

    // Climate anomaly bars (temperature if the map shows temperature, otherwise rainfall)
    const useTemp = state.metric === "temp";
    const key = useTemp ? "t2m_anomaly" : "rain_anomaly";
    document.getElementById("district-climate-title").textContent =
      useTemp ? "Temperature vs this district's normal (SD)" : "Rainfall vs this district's normal (SD)";
    const cel = document.getElementById("district-climate");
    const cw = cel.clientWidth;
    const ch = cel.clientHeight;
    const cx = d3.scaleBand().domain(YEARS).range([m.left, cw - m.right]).padding(0.25);
    const cy = d3.scaleLinear().domain([-3, 3]).range([ch - m.bottom, m.top]);
    const csvg = d3.select(cel).selectAll("svg").data([null]).join("svg").attr("viewBox", `0 0 ${cw} ${ch}`)
      .attr("role", "img").attr("aria-label", `${useTemp ? "Temperature" : "Rainfall"} anomalies in ${name}`);
    csvg.selectAll("g.gridline").data([null]).join("g").attr("class", "gridline").attr("transform", `translate(${m.left},0)`)
      .call(d3.axisLeft(cy).tickValues([-2, 0, 2]).tickSize(-(cw - m.left - m.right)).tickFormat(""));
    csvg.selectAll("g.y-axis").data([null]).join("g").attr("class", "axis y-axis").attr("transform", `translate(${m.left},0)`)
      .call(d3.axisLeft(cy).tickValues([-2, 0, 2]).tickFormat(fmtSigned0).tickSize(0).tickPadding(6))
      .call((g) => g.select(".domain").remove());
    csvg.selectAll("g.x-axis").data([null]).join("g").attr("class", "axis x-axis").attr("transform", `translate(0,${ch - m.bottom})`)
      .call(d3.axisBottom(cx).tickValues(YEARS.filter((yy) => yy % 5 === 0)).tickSizeOuter(0));
    const low = useTemp ? css("--map-series") : css("--who-series");   // cooler = blue, drier = orange
    const high = useTemp ? css("--who-series") : css("--map-series");  // warmer = orange, wetter = blue
    csvg.selectAll("rect.bar").data(YEARS).join("rect").attr("class", "bar")
      .attr("x", (yy) => cx(yy)).attr("width", cx.bandwidth())
      .attr("y", (yy) => cy(Math.max(0, s[key][idx(yy)] ?? 0)))
      .attr("height", (yy) => Math.abs(cy(s[key][idx(yy)] ?? 0) - cy(0)))
      .attr("rx", 2)
      .attr("fill", (yy) => ((s[key][idx(yy)] ?? 0) >= 0 ? high : low))
      .attr("opacity", (yy) => (yy === state.year ? 1 : 0.45));
    csvg.selectAll("text.ends").data(useTemp ? ["warmer ↑", "cooler ↓"] : ["wetter ↑", "drier ↓"]).join("text")
      .attr("class", "ends chart-note").attr("x", cw - m.right).attr("y", (d, k) => (k === 0 ? m.top + 4 : ch - m.bottom - 4))
      .attr("text-anchor", "end").text((d) => d);
    const bx = d3.scaleLinear().domain([FIRST, YEARS[YEARS.length - 1]]).range([cx(FIRST) + cx.bandwidth() / 2, cx(YEARS[YEARS.length - 1]) + cx.bandwidth() / 2]);
    addYearHover(csvg, bx, m, ch, (k) => `<strong>${name}, ${YEARS[k]}</strong>` +
      (useTemp
        ? row("Temperature", `${fmt1(s.t2m[k])} °C`) + row("vs normal", `${fmtSigned2(s.t2m_anomaly[k])} SD`)
        : row("Rainfall", `${fmt0(s.rain_mm[k])} mm`) + row("vs normal", `${fmtSigned2(s.rain_anomaly[k])} SD`)));
  }

  function addYearHover(svg, x, m, height, html) {
    const [x0, x1] = x.range();
    svg.selectAll("rect.overlay").data([null]).join("rect").attr("class", "overlay")
      .attr("x", x0 - 6).attr("y", m.top).attr("width", x1 - x0 + 12).attr("height", height - m.top - m.bottom)
      .attr("fill", "transparent").style("cursor", "pointer")
      .on("mousemove", (event) => {
        const year = Math.max(FIRST, Math.min(YEARS[YEARS.length - 1], Math.round(x.invert(d3.pointer(event)[0]))));
        showTip(html(idx(year)), event);
      })
      .on("mouseleave", hideTip)
      .on("click", (event) => setYear(Math.round(x.invert(d3.pointer(event)[0]))));
  }

  // ---------------------------------------------------------------------------
  // Readout, explanation, table
  // ---------------------------------------------------------------------------
  function gapRatio(k) {
    const who = D.national.who_estimated[k];
    const map = D.national.map[k];
    return who !== null && map ? who / map : null;
  }

  function renderReadout() {
    const k = idx(state.year);
    const who = D.national.who_estimated[k];
    const map = D.national.map[k];
    document.getElementById("readout-year").textContent = state.year;
    document.getElementById("readout-who").textContent = who === null ? "n/a" : fmt0(who);
    document.getElementById("readout-map").textContent = fmt0(map);
    const ratio = gapRatio(k);
    let text;
    if (ratio === null) text = `<span class="muted">WHO has not published an estimate for ${state.year} yet.</span>`;
    else if (ratio >= 1.5) text = `WHO's estimate is <strong>${fmt1(ratio)}×</strong> the model's.`;
    else if (ratio <= 1 / 1.5) text = `WHO's estimate is <strong>${fmt1(ratio)}×</strong> the model's (lower).`;
    else text = `The two roughly agree <span class="muted">(WHO ÷ MAP = ${fmt1(ratio)}×)</span>.`;
    const confirmed = D.national.who_confirmed[k];
    if (confirmed !== null) text += ` <span class="muted">Reported confirmed cases alone: ${fmt0(confirmed)} per 1,000.</span>`;
    document.getElementById("readout-gap").innerHTML = text;
  }

  function renderHow() {
    const parts = [];
    const metricText = {
      incidence: "The map shows MAP's modelled malaria incidence: the model's ~5 km estimates averaged within each district, weighted by where people live.",
      change: `The map shows how much each district's MAP incidence has changed since ${BASE_YEAR}, the low point before WHO's surge. Red means it rose, blue means it fell.`,
      rain: "The map shows whether each district had more or less rain than its own 1999–2025 normal, in standard deviations (SD). Comparing each district with itself matters: 1,200 mm is a dry year in the highlands but a wet one in the east.",
      temp: "The map shows whether each district was warmer or cooler than its own normal, in standard deviations. Temperature comes from ~55 km model cells adjusted to each district's elevation.",
    }[state.metric];
    parts.push(metricText);
    if (state.colorScale === "fixed") {
      parts.push(state.metric === "incidence"
        ? "The colour scale is the same for every year, so you can compare years: notice how much paler the map gets after 2004, and how little it darkens during the 2012–2017 surge."
        : "The colour scale is the same for every year, so a strong colour always means a big difference.");
    } else {
      parts.push("The colour scale is refitted to this year only. That's good for seeing which districts rank highest, but it hides change over time: every year looks equally dark. Switch back to compare years.");
    }
    parts.push(state.axis === "linear"
      ? "The national chart uses a linear scale, which shows the absolute gap: hundreds of extra cases per 1,000 at the 2017 peak."
      : "The national chart uses a log scale, where equal distances mean equal ratios. It shows the two series agreeing in 2000–2002, then pulling apart to about 11× in 2017.");
    document.getElementById("how-text").textContent = parts.join(" ");
  }

  const tableWrap = document.getElementById("table-wrap");
  const COLUMNS = [
    { key: "name", label: "District", value: (n) => n, text: (n) => n },
    { key: "province", label: "Province", value: (n, f) => f.province, text: (n, f) => f.province.replace(" Province", "") },
    { key: "incidence", label: "MAP incidence", value: (n, f, s, i) => s.incidence[i], text: (n, f, s, i) => fmt1(s.incidence[i]) },
    { key: "range", label: "95% range", value: (n, f, s, i) => s.uci[i] - s.lci[i], text: (n, f, s, i) => `${fmt0(s.lci[i])}–${fmt0(s.uci[i])}` },
    { key: "change", label: `vs ${BASE_YEAR}`, value: (n, f, s, i) => METRICS.change.value(s, i) ?? -Infinity,
      text: (n, f, s, i) => { const v = METRICS.change.value(s, i); return v === null ? "–" : `${fmtSigned0(v)}%`; } },
    { key: "rain", label: "Rain (mm)", value: (n, f, s, i) => s.rain_mm[i], text: (n, f, s, i) => fmt0(s.rain_mm[i]) },
    { key: "rain_anomaly", label: "Rain vs normal", value: (n, f, s, i) => s.rain_anomaly[i], text: (n, f, s, i) => `${fmtSigned1(s.rain_anomaly[i])} SD` },
    { key: "t2m", label: "Temp (°C)", value: (n, f, s, i) => s.t2m[i], text: (n, f, s, i) => fmt1(s.t2m[i]) },
    { key: "t2m_anomaly", label: "Temp vs normal", value: (n, f, s, i) => s.t2m_anomaly[i], text: (n, f, s, i) => `${fmtSigned1(s.t2m_anomaly[i])} SD` },
  ];
  function renderTable() {
    if (tableWrap.hidden) return;
    document.getElementById("table-sub").textContent = `Every district in ${state.year}. Click a column to sort, a row to select.`;
    const i = idx(state.year);
    const col = COLUMNS.find((c) => c.key === state.sort.key);
    const rows = names.map((n) => {
      const f = D.districts.features.find((d) => d.properties.name === n).properties;
      return { n, f, s: D.district_series[n] };
    }).sort((a, b) => {
      const va = col.value(a.n, a.f, a.s, i);
      const vb = col.value(b.n, b.f, b.s, i);
      return (va < vb ? -1 : va > vb ? 1 : 0) * state.sort.dir;
    });
    const table = d3.select(tableWrap).selectAll("table").data([null]).join("table");
    table.selectAll("thead").data([null]).join("thead").selectAll("tr").data([null]).join("tr")
      .selectAll("th").data(COLUMNS).join("th")
      .attr("scope", "col")
      .attr("aria-sort", (c) => (c.key === state.sort.key ? (state.sort.dir > 0 ? "ascending" : "descending") : null))
      .text((c) => c.label + (c.key === state.sort.key ? (state.sort.dir > 0 ? " ↑" : " ↓") : ""))
      .on("click", (event, c) => {
        state.sort = { key: c.key, dir: c.key === state.sort.key ? -state.sort.dir : (c.key === "name" || c.key === "province" ? 1 : -1) };
        renderTable();
      });
    table.selectAll("tbody").data([null]).join("tbody").selectAll("tr").data(rows, (r) => r.n).join("tr")
      .classed("selected", (r) => r.n === state.district)
      .on("click", (event, r) => selectDistrict(r.n))
      .order()
      .selectAll("td").data((r) => COLUMNS.map((c) => c.text(r.n, r.f, r.s, i))).join("td").text((d) => d);
  }

  // ---------------------------------------------------------------------------
  // Wiring
  // ---------------------------------------------------------------------------
  function render() {
    renderReadout();
    renderHow();
    renderMap();
    renderNational();
    renderDistrict();
    renderTable();
  }

  const slider = document.getElementById("year");
  function setYear(year) {
    state.year = Math.max(FIRST, Math.min(YEARS[YEARS.length - 1], year));
    slider.value = state.year;
    render();
  }
  function selectDistrict(name) {
    state.district = name;
    render();
  }

  slider.addEventListener("input", () => setYear(+slider.value));

  document.querySelectorAll(".segmented").forEach((group) => {
    const key = group.dataset.control;
    group.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        state[key] = btn.dataset.value;
        group.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
        render();
      });
    });
  });

  const playBtn = document.getElementById("play");
  let timer = null;
  function stop() {
    clearInterval(timer);
    timer = null;
    state.playing = false;
    playBtn.textContent = "▶";
    playBtn.setAttribute("aria-pressed", "false");
    playBtn.setAttribute("aria-label", "Play through the years");
  }
  playBtn.addEventListener("click", () => {
    if (state.playing) { stop(); return; }
    if (state.year >= YEARS[YEARS.length - 1]) setYear(FIRST);
    state.playing = true;
    playBtn.textContent = "❚❚";
    playBtn.setAttribute("aria-pressed", "true");
    playBtn.setAttribute("aria-label", "Pause");
    timer = setInterval(() => {
      if (state.year >= YEARS[YEARS.length - 1]) { stop(); return; }
      setYear(state.year + 1);
    }, 700);
  });

  const tableToggle = document.getElementById("table-toggle");
  tableToggle.addEventListener("click", () => {
    tableWrap.hidden = !tableWrap.hidden;
    tableToggle.setAttribute("aria-expanded", String(!tableWrap.hidden));
    tableToggle.textContent = tableWrap.hidden ? "Show table" : "Hide table";
    renderTable();
  });

  // Redraw on resize and when the colour scheme changes (dark/light)
  let resizeFrame = null;
  new ResizeObserver(() => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(render);
  }).observe(document.querySelector(".grid"));
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);

  render();
})();
