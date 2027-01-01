/** @odoo-module ignore **/
/* Public page of a shared AXSync Insight Dashboard: plain script, no Odoo web client. */
(function () {
    "use strict";

    const ROW = 110;
    const GAP = 14;

    function start() {
        const root = document.getElementById("axi_share");
        if (!root || !window.AxiCharts) {
            return;
        }
        const C = window.AxiCharts;
        const esc = C.esc;
        const config = JSON.parse(root.dataset.config || "{}");
        const embed = root.dataset.embed === "1";
        const token = root.dataset.token;
        let items = [];
        let period = { preset: config.date_preset || "all", start: config.date_start, end: config.date_end };

        root.classList.add("o_axi_theme_" + (config.theme || "light"));
        if (config.theme === "custom" && config.colors) {
            root.style.setProperty("--axi-bg", config.colors.background);
            root.style.setProperty("--axi-card", config.colors.card);
            root.style.setProperty("--axi-text", config.colors.text);
        }
        (config.palette || []).forEach((c, i) => root.style.setProperty("--axi-c" + i, c));
        document.body.style.background = "var(--axi-bg)";

        function colors() {
            const dark = config.theme === "dark";
            const custom = config.theme === "custom";
            return {
                palette: config.palette || [],
                textColor: custom ? config.colors.text : dark ? "#e2e8f0" : "#1f2937",
                cardColor: custom ? config.colors.card : dark ? "#1e293b" : "#ffffff",
                gridColor: dark ? "#334155" : "#e5e7eb",
                numberFormat: config.number_format || "short",
            };
        }

        function layout() {
            const presets = (config.presets || []).map((p) => `<option value="${esc(p.key)}" ${p.key === period.preset ? "selected" : ""}>${esc(p.label)}</option>`).join("");
            root.innerHTML = `
                <div class="axi_share_head">
                    ${embed ? "" : `<h1 class="axi_share_title">${esc(config.name || "")}</h1>`}
                    <select class="axi_share_period" aria-label="Period">${presets}</select>
                </div>
                <div class="o_axi_grid axi_share_grid"></div>
                ${embed ? "" : '<div class="axi_share_foot">AXSync Insight Dashboard</div>'}`;
            root.querySelector(".axi_share_period").addEventListener("change", (ev) => {
                period = { preset: ev.target.value };
                load();
            });
        }

        function size(grid, item) {
            const width = grid.clientWidth || 1000;
            const cols = width < 760 ? 12 : parseInt(item.width);
            const colWidth = (width - GAP * 11) / 12;
            const h = parseInt(item.height);
            return { w: Math.max(120, Math.floor(colWidth * cols + GAP * (cols - 1) - 28)), h: Math.max(40, ROW * h + GAP * (h - 1) - 56) };
        }

        function card(grid, item) {
            const s = size(grid, item);
            const opts = Object.assign(colors(), { w: s.w, h: s.h });
            const data = item.data || {};
            const style = `grid-column: span ${parseInt(item.width)}; grid-row: span ${parseInt(item.height)};${item.color ? " --axi-accent: " + item.color + ";" : ""}`;
            const fmt = (v, compact) => C.number(v, item.format, config.number_format, compact);
            let body = "";
            if (item.error) {
                body = `<div class="o_axi_item_error">${esc(item.error)}</div>`;
            } else if (item.type === "tile" || item.type === "kpi") {
                const cmp = "previous" in data ? C.compare(data.value || 0, data.previous, item.compare_display) : null;
                let extra = "";
                if (cmp) {
                    const good = cmp.diff === 0 ? "" : (item.lower_is_better ? cmp.diff < 0 : cmp.diff > 0) ? "o_axi_good" : "o_axi_bad";
                    extra += `<div class="o_axi_compare ${good}">${esc(cmp.text)} <span class="o_axi_muted">vs previous</span></div>`;
                }
                let visual = "";
                if (item.type === "kpi") {
                    const svg = C.kpiVisual(item, data, Object.assign({}, opts, { w: Math.min(s.w, 220), h: Math.max(50, s.h - 54) }));
                    if (svg) {
                        visual = `<div class="o_axi_kpi_visual">${svg}</div>`;
                    }
                    if (data.target) {
                        const pct = Math.max(0, (data.value || 0) / data.target);
                        if (item.kpi_style === "bar" || item.kpi_style === "bullet") {
                            extra += `<div class="o_axi_progress"><div class="o_axi_progress_bar" style="width: ${Math.min(100, pct * 100)}%"></div></div>`;
                        }
                        extra += `<div class="o_axi_target">${Math.round(pct * 100)}% of ${esc(fmt(data.target))}</div>`;
                    }
                }
                const icon = item.type === "tile" && item.icon_image ? `<div class="o_axi_value_icon"><img src="${esc(item.icon_image)}" alt=""/></div>` : "";
                return `<div class="o_axi_card o_axi_type_${esc(item.type)} o_axi_tile_${esc(item.tile_style)}" style="${style}"><div class="o_axi_value_card">
                    <div class="o_axi_value_head">${icon}<div class="o_axi_value_title">${esc(item.name)}</div></div>
                    ${visual}<div class="o_axi_value">${esc(fmt(data.value))}</div>${extra}</div></div>`;
            } else if (item.type === "list") {
                const head = (data.columns || []).map((c) => `<th class="${c.number ? "text-end" : ""}">${esc(c.label)}</th>`).join("");
                const rows = (data.rows || []).map((r) => "<tr>" + r.cells.map((cell) => `<td class="${cell.number ? "text-end" : ""}">${esc(cell.number ? fmt(cell.value) : cell.text)}</td>`).join("") + "</tr>").join("");
                body = `<div class="o_axi_table_wrap"><table class="o_axi_table"><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
            } else if (item.type === "iframe") {
                body = `<iframe class="o_axi_iframe" src="${esc(data.url)}" loading="lazy" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-popups" title="${esc(item.name)}"></iframe>`;
            } else if (item.type === "text") {
                body = `<div class="o_axi_text">${data.html || ""}</div>`;
            } else {
                body = `<div class="o_axi_chart">${C.chart(item, data, opts)}</div>`;
            }
            return `<div class="o_axi_card o_axi_type_${esc(item.type)}" style="${style}"><div class="o_axi_card_head"><div class="o_axi_card_title">${esc(item.name)}</div></div><div class="o_axi_card_body">${body}</div></div>`;
        }

        function render() {
            const grid = root.querySelector(".axi_share_grid");
            if (!grid) {
                return;
            }
            grid.innerHTML = items.length ? items.map((item) => card(grid, item)).join("") : '<div class="axi_share_empty">Nothing to show.</div>';
        }

        async function load() {
            const grid = root.querySelector(".axi_share_grid");
            grid.classList.add("axi_share_busy");
            try {
                const response = await fetch(`/axi/share/${encodeURIComponent(token)}/data?period=${encodeURIComponent(JSON.stringify(period))}`, { credentials: "same-origin" });
                if (!response.ok) {
                    throw new Error(response.status);
                }
                const result = await response.json();
                items = result.items || [];
                render();
            } catch {
                grid.innerHTML = '<div class="axi_share_empty">This dashboard is not available.</div>';
            } finally {
                grid.classList.remove("axi_share_busy");
            }
        }

        layout();
        load();
        let timer = null;
        window.addEventListener("resize", () => {
            clearTimeout(timer);
            timer = setTimeout(render, 150);
        });
        if (config.refresh_interval) {
            setInterval(() => {
                if (!document.hidden) {
                    load();
                }
            }, Math.max(30, config.refresh_interval) * 1000);
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
