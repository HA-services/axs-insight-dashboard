/** @odoo-module ignore **/
/*
 * AXSync Insight Dashboard: number formatting and SVG charts.
 *
 * Plain script (no module system) so that the back end and the public shared page use the same code.
 * Every function returns markup as a string; texts are escaped.
 */
(function () {
    "use strict";

    const FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif";

    function esc(value) {
        return String(value === undefined || value === null ? "" : value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    // ------------------------------------------------------------------ numbers

    function group(intPart, style) {
        if (style === "indian") {
            const last = intPart.slice(-3);
            const rest = intPart.slice(0, -3);
            return rest ? rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + last : last;
        }
        const sep = style === "colombian" ? "." : ",";
        return intPart.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
    }

    function fixed(value, decimals, style) {
        const negative = value < 0;
        const text = Math.abs(value).toFixed(decimals);
        const [intPart, decPart] = text.split(".");
        const dec = style === "colombian" ? "," : ".";
        return (negative ? "-" : "") + group(intPart, style) + (decPart ? dec + decPart : "");
    }

    function autoDecimals(value, decimals) {
        if (decimals !== undefined && decimals !== null && decimals >= 0) {
            return decimals;
        }
        return Number.isInteger(Math.round(value * 100) / 100) ? 0 : 2;
    }

    function number(value, fmt, dashboardFormat, compact) {
        fmt = fmt || {};
        value = Number(value) || 0;
        let style = fmt.number_format && fmt.number_format !== "dashboard" ? fmt.number_format : dashboardFormat;
        style = style || "short";
        const abs = Math.abs(value);
        let text;
        if (style === "short" || (compact && style === "exact")) {
            const steps = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]];
            const step = steps.find(([size]) => abs >= size);
            if (step && (compact || abs >= 1e4)) {
                const scaled = value / step[0];
                text = fixed(scaled, Math.abs(scaled) >= 100 ? 0 : 1, "exact").replace(/\.0$/, "") + step[1];
            } else {
                text = fixed(value, compact ? Math.min(autoDecimals(value, fmt.decimals), 1) : autoDecimals(value, fmt.decimals), "exact");
            }
        } else if (style === "indian") {
            if (abs >= 1e7) {
                text = fixed(value / 1e7, 2, "exact").replace(/\.?0+$/, "") + " Cr";
            } else if (abs >= 1e5) {
                text = fixed(value / 1e5, 2, "exact").replace(/\.?0+$/, "") + " L";
            } else {
                text = fixed(value, compact ? 0 : autoDecimals(value, fmt.decimals), "indian");
            }
        } else if (style === "colombian") {
            text = fixed(value, compact ? 0 : autoDecimals(value, fmt.decimals), "colombian");
        } else {
            text = fixed(value, compact ? 0 : autoDecimals(value, fmt.decimals), "exact");
        }
        if (fmt.unit === "monetary" && fmt.currency) {
            text = fmt.currency.position === "before" ? fmt.currency.symbol + "\u00a0" + text : text + "\u00a0" + fmt.currency.symbol;
        } else if (fmt.unit === "percent") {
            text += "%";
        }
        return (fmt.prefix || "") + text + (fmt.suffix || "");
    }

    function compare(value, previous, display) {
        if (previous === null || previous === undefined) {
            return null;
        }
        const diff = value - previous;
        let text;
        if (display === "ratio") {
            text = previous ? (value / previous).toFixed(2) + "x" : "n/a";
        } else if (display === "difference") {
            text = (diff >= 0 ? "+" : "") + fixed(diff, autoDecimals(diff), "exact");
        } else {
            text = previous ? (diff >= 0 ? "+" : "") + ((diff / Math.abs(previous)) * 100).toFixed(1) + "%" : (value ? "+100%" : "0%");
        }
        return { diff, text, direction: diff > 0 ? "up" : diff < 0 ? "down" : "flat" };
    }

    // ------------------------------------------------------------------ helpers

    function color(palette, index, item) {
        if (item && item.color && index === 0) {
            return item.color;
        }
        const colors = palette && palette.length ? palette : ["#2563eb", "#0ea5e9", "#14b8a6", "#6366f1", "#f59e0b", "#ef4444"];
        return colors[index % colors.length];
    }

    function niceTicks(min, max, count) {
        if (min === max) {
            max = min + (min === 0 ? 1 : Math.abs(min) * 0.5);
        }
        const span = max - min;
        const raw = span / Math.max(count, 1);
        const mag = Math.pow(10, Math.floor(Math.log10(raw)));
        const norm = raw / mag;
        const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
        const start = Math.floor(min / step) * step;
        const end = Math.ceil(max / step) * step;
        const ticks = [];
        for (let v = start; v <= end + step / 2; v += step) {
            ticks.push(Math.round(v / step) * step);
        }
        return ticks;
    }

    function truncate(text, max) {
        text = String(text);
        return text.length > max ? text.slice(0, Math.max(1, max - 1)) + "\u2026" : text;
    }

    function svgOpen(w, h, extra) {
        return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" font-family="${FONT}" ${extra || ""}>`;
    }

    function legend(series, palette, item, w, textColor) {
        let x = 0;
        let out = "";
        const rows = [[]];
        series.forEach((serie, index) => {
            const label = truncate(serie.name, 22);
            const width = 18 + label.length * 6.6 + 14;
            if (x + width > w && rows[rows.length - 1].length) {
                rows.push([]);
                x = 0;
            }
            rows[rows.length - 1].push({ label, index, x });
            x += width;
        });
        rows.slice(0, 2).forEach((row, r) => {
            row.forEach(({ label, index, x }) => {
                out += `<rect x="${x}" y="${r * 18 + 3}" width="10" height="10" rx="2" fill="${color(palette, index, item)}"/>`;
                out += `<text x="${x + 15}" y="${r * 18 + 12}" font-size="11" fill="${textColor}">${esc(label)}</text>`;
            });
        });
        return { svg: out, height: Math.min(rows.length, 2) * 18 + 4 };
    }

    function smoothPath(points) {
        if (points.length < 3) {
            return points.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
        }
        let d = `M${points[0][0].toFixed(1)},${points[0][1].toFixed(1)}`;
        for (let i = 0; i < points.length - 1; i++) {
            const p0 = points[i - 1] || points[i];
            const p1 = points[i];
            const p2 = points[i + 1];
            const p3 = points[i + 2] || p2;
            const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
            const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
            d += ` C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
        }
        return d;
    }

    function empty(w, h, textColor, message) {
        return svgOpen(w, h) + `<text x="${w / 2}" y="${h / 2}" text-anchor="middle" font-size="13" fill="${textColor}" opacity="0.6">${esc(message || "No data for this period")}</text></svg>`;
    }

    // ------------------------------------------------------------------ axis charts

    function axisChart(item, data, opts) {
        const { w, h, palette, textColor, gridColor } = opts;
        const labels = data.labels || [];
        const series = data.series || [];
        if (!labels.length || !series.length) {
            return empty(w, h, textColor, opts.emptyText);
        }
        const type = item.type;
        const horizontal = type === "hbar";
        const stacked = type === "stacked";
        const fmt = item.format;
        const showLegend = item.options.show_legend && series.length > 1;
        const leg = showLegend ? legend(series, palette, item, w, textColor) : { svg: "", height: 0 };
        const top = leg.height + 8;
        let values = [];
        if (stacked) {
            labels.forEach((_l, i) => {
                let pos = 0;
                let neg = 0;
                series.forEach((s) => {
                    const v = s.values[i] || 0;
                    if (v >= 0) {
                        pos += v;
                    } else {
                        neg += v;
                    }
                });
                values.push(pos, neg);
            });
        } else {
            series.forEach((s) => (values = values.concat(s.values)));
        }
        const minV = Math.min(0, ...values);
        const maxV = Math.max(0, ...values);
        const ticks = niceTicks(minV, maxV, horizontal ? Math.max(2, Math.floor(w / 110)) : Math.max(2, Math.floor(h / 55)));
        const lo = ticks[0];
        const hi = ticks[ticks.length - 1];
        const tickLabels = ticks.map((t) => number(t, fmt, opts.numberFormat, true));
        let out = svgOpen(w, h) + leg.svg;
        if (horizontal) {
            const labelWidth = Math.min(Math.max(...labels.map((l) => String(l).length)) * 6.4 + 10, w * 0.38);
            const left = labelWidth + 6;
            const right = 14;
            const bottom = 20;
            const plotW = w - left - right;
            const plotH = h - top - bottom;
            const x = (v) => left + ((v - lo) / (hi - lo || 1)) * plotW;
            ticks.forEach((t, i) => {
                out += `<line x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${top + plotH}" stroke="${gridColor}"/>`;
                out += `<text x="${x(t)}" y="${h - 5}" font-size="10" text-anchor="middle" fill="${textColor}" opacity="0.7">${esc(tickLabels[i])}</text>`;
            });
            const band = plotH / labels.length;
            const barH = Math.max(2, Math.min(28, (band * 0.72) / series.length));
            labels.forEach((label, i) => {
                const cy = top + band * i + band / 2;
                out += `<text x="${left - 6}" y="${cy + 4}" font-size="11" text-anchor="end" fill="${textColor}">${esc(truncate(label, Math.floor(labelWidth / 6.4)))}<title>${esc(label)}</title></text>`;
                series.forEach((serie, s) => {
                    const v = serie.values[i] || 0;
                    const y = cy - (barH * series.length) / 2 + s * barH;
                    const x0 = x(Math.min(0, v));
                    const bw = Math.max(1, Math.abs(x(v) - x(0)));
                    out += `<rect class="axi_shape" data-axi-index="${i}" data-axi-series="${s}" x="${x0}" y="${y}" width="${bw}" height="${barH - 1}" rx="3" fill="${color(palette, s, item)}"><title>${esc(label)}: ${esc(number(v, fmt, opts.numberFormat))}</title></rect>`;
                    if (item.options.show_values) {
                        out += `<text x="${x0 + bw + 4}" y="${y + barH / 2 + 3}" font-size="10" fill="${textColor}">${esc(number(v, fmt, opts.numberFormat, true))}</text>`;
                    }
                });
            });
            return out + "</svg>";
        }
        const maxTick = Math.max(...tickLabels.map((t) => t.length));
        const left = maxTick * 6.2 + 12;
        const right = 10;
        const bottom = 26;
        const plotW = w - left - right;
        const plotH = h - top - bottom;
        const y = (v) => top + plotH - ((v - lo) / (hi - lo || 1)) * plotH;
        ticks.forEach((t, i) => {
            out += `<line x1="${left}" x2="${w - right}" y1="${y(t)}" y2="${y(t)}" stroke="${gridColor}"/>`;
            out += `<text x="${left - 6}" y="${y(t) + 3}" font-size="10" text-anchor="end" fill="${textColor}" opacity="0.7">${esc(tickLabels[i])}</text>`;
        });
        const band = plotW / labels.length;
        const every = Math.max(1, Math.ceil((labels.length * 64) / plotW));
        const maxChars = Math.max(3, Math.floor((band * every) / 6.2));
        labels.forEach((label, i) => {
            if (i % every === 0) {
                out += `<text x="${left + band * i + band / 2}" y="${h - 8}" font-size="10" text-anchor="middle" fill="${textColor}" opacity="0.8">${esc(truncate(label, maxChars))}<title>${esc(label)}</title></text>`;
            }
        });
        if (type === "line" || type === "area") {
            series.forEach((serie, s) => {
                const c = color(palette, s, item);
                const points = serie.values.map((v, i) => [left + band * i + band / 2, y(v || 0)]);
                const path = item.options.smooth ? smoothPath(points) : points.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
                if (type === "area") {
                    const base = y(Math.max(lo, 0));
                    out += `<path d="${path} L${points[points.length - 1][0].toFixed(1)},${base} L${points[0][0].toFixed(1)},${base} Z" fill="${c}" opacity="${series.length > 1 ? 0.18 : 0.22}"/>`;
                }
                out += `<path d="${path}" fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>`;
                const r = labels.length > 40 ? 2 : 3.5;
                points.forEach((p, i) => {
                    out += `<circle class="axi_shape" data-axi-index="${i}" data-axi-series="${s}" cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${r}" fill="${opts.cardColor}" stroke="${c}" stroke-width="2"><title>${esc(labels[i])} (${esc(serie.name)}): ${esc(number(serie.values[i], fmt, opts.numberFormat))}</title></circle>`;
                    if (item.options.show_values && i % every === 0) {
                        out += `<text x="${p[0]}" y="${p[1] - 8}" font-size="10" text-anchor="middle" fill="${textColor}">${esc(number(serie.values[i], fmt, opts.numberFormat, true))}</text>`;
                    }
                });
            });
            return out + "</svg>";
        }
        // vertical bars, grouped or stacked
        const groupWidth = band * 0.72;
        const barW = stacked ? groupWidth : Math.max(1, groupWidth / series.length);
        labels.forEach((label, i) => {
            let pos = 0;
            let neg = 0;
            series.forEach((serie, s) => {
                const v = serie.values[i] || 0;
                let y0;
                let y1;
                let x0 = left + band * i + (band - groupWidth) / 2;
                if (stacked) {
                    if (v >= 0) {
                        y0 = y(pos + v);
                        y1 = y(pos);
                        pos += v;
                    } else {
                        y0 = y(neg);
                        y1 = y(neg + v);
                        neg += v;
                    }
                } else {
                    x0 += s * barW;
                    y0 = y(Math.max(v, 0));
                    y1 = y(Math.min(v, 0));
                }
                const bh = Math.max(v ? 1 : 0, y1 - y0);
                out += `<rect class="axi_shape" data-axi-index="${i}" data-axi-series="${s}" x="${x0.toFixed(1)}" y="${y0.toFixed(1)}" width="${Math.max(1, barW - 1).toFixed(1)}" height="${bh.toFixed(1)}" rx="${Math.min(3, barW / 4)}" fill="${color(palette, s, item)}"><title>${esc(label)}${series.length > 1 ? " (" + esc(serie.name) + ")" : ""}: ${esc(number(v, fmt, opts.numberFormat))}</title></rect>`;
                if (item.options.show_values && !stacked && barW > 18) {
                    out += `<text x="${(x0 + barW / 2).toFixed(1)}" y="${(y0 - 4).toFixed(1)}" font-size="10" text-anchor="middle" fill="${textColor}">${esc(number(v, fmt, opts.numberFormat, true))}</text>`;
                }
            });
            if (item.options.show_values && stacked && groupWidth > 18) {
                out += `<text x="${(left + band * i + band / 2).toFixed(1)}" y="${(y(pos) - 4).toFixed(1)}" font-size="10" text-anchor="middle" fill="${textColor}">${esc(number(pos + neg, fmt, opts.numberFormat, true))}</text>`;
            }
        });
        return out + "</svg>";
    }

    // ------------------------------------------------------------------ pie, doughnut, funnel, radar

    function pieChart(item, data, opts) {
        const { w, h, palette, textColor } = opts;
        const labels = data.labels || [];
        const values = ((data.series || [])[0] || { values: [] }).values.map((v) => Math.max(0, v || 0));
        const total = values.reduce((a, b) => a + b, 0);
        if (!labels.length || !total) {
            return empty(w, h, textColor, opts.emptyText);
        }
        const side = w > h * 1.35 && item.options.show_legend;
        const size = side ? Math.min(h - 12, w * 0.55) : Math.min(w - 12, h - (item.options.show_legend ? 18 * Math.min(labels.length, 4) + 14 : 12));
        const r = Math.max(20, size / 2);
        const cx = side ? r + 8 : w / 2;
        const cy = side ? h / 2 : r + 6;
        const inner = item.type === "doughnut" ? r * 0.6 : 0;
        let out = svgOpen(w, h);
        let angle = -Math.PI / 2;
        values.forEach((v, i) => {
            const slice = (v / total) * Math.PI * 2;
            const c = color(palette, i, i === 0 ? item : null);
            const tip = `<title>${esc(labels[i])}: ${esc(number(v, item.format, opts.numberFormat))} (${((v / total) * 100).toFixed(1)}%)</title>`;
            if (slice >= Math.PI * 2 - 1e-6) {
                out += `<circle class="axi_shape" data-axi-index="${i}" data-axi-series="0" cx="${cx}" cy="${cy}" r="${r}" fill="${c}">${tip}</circle>`;
                if (inner) {
                    out += `<circle cx="${cx}" cy="${cy}" r="${inner}" fill="${opts.cardColor}"/>`;
                }
            } else if (v > 0) {
                const a1 = angle + slice;
                const large = slice > Math.PI ? 1 : 0;
                const p = (rad, a) => [cx + rad * Math.cos(a), cy + rad * Math.sin(a)];
                const [x1, y1] = p(r, angle);
                const [x2, y2] = p(r, a1);
                let d;
                if (inner) {
                    const [x3, y3] = p(inner, a1);
                    const [x4, y4] = p(inner, angle);
                    d = `M${x1},${y1} A${r},${r} 0 ${large} 1 ${x2},${y2} L${x3},${y3} A${inner},${inner} 0 ${large} 0 ${x4},${y4} Z`;
                } else {
                    d = `M${cx},${cy} L${x1},${y1} A${r},${r} 0 ${large} 1 ${x2},${y2} Z`;
                }
                out += `<path class="axi_shape" data-axi-index="${i}" data-axi-series="0" d="${d}" fill="${c}" stroke="${opts.cardColor}" stroke-width="1.5">${tip}</path>`;
                if (item.options.show_values && slice > 0.3) {
                    const mid = angle + slice / 2;
                    const lr = inner ? (r + inner) / 2 : r * 0.62;
                    out += `<text x="${cx + lr * Math.cos(mid)}" y="${cy + lr * Math.sin(mid) + 4}" font-size="11" text-anchor="middle" fill="#fff" font-weight="600">${((v / total) * 100).toFixed(0)}%</text>`;
                }
            }
            angle += slice;
        });
        if (inner) {
            out += `<text x="${cx}" y="${cy + 2}" text-anchor="middle" font-size="${Math.max(11, Math.min(20, inner / 3))}" font-weight="600" fill="${textColor}">${esc(number(total, item.format, opts.numberFormat, true))}</text>`;
            out += `<text x="${cx}" y="${cy + 18}" text-anchor="middle" font-size="10" fill="${textColor}" opacity="0.6">${esc(opts.totalText || "Total")}</text>`;
        }
        if (item.options.show_legend) {
            const rows = side ? Math.floor((h - 8) / 20) : 4;
            const shown = labels.slice(0, rows);
            shown.forEach((label, i) => {
                const lx = side ? cx + r + 18 : 8 + (i % 2) * (w / 2);
                const ly = side ? cy - (shown.length * 20) / 2 + i * 20 + 10 : cy + r + 16 + Math.floor(i / 2) * 18;
                const maxChars = Math.max(6, Math.floor(((side ? w - lx : w / 2) - 80) / 6.4));
                out += `<rect x="${lx}" y="${ly - 9}" width="10" height="10" rx="2" fill="${color(palette, i, i === 0 ? item : null)}"/>`;
                out += `<text x="${lx + 15}" y="${ly}" font-size="11" fill="${textColor}">${esc(truncate(label, maxChars))} <tspan opacity="0.6">${((values[i] / total) * 100).toFixed(0)}%</tspan><title>${esc(label)}</title></text>`;
            });
        }
        return out + "</svg>";
    }

    function funnelChart(item, data, opts) {
        const { w, h, palette, textColor } = opts;
        const labels = data.labels || [];
        const values = ((data.series || [])[0] || { values: [] }).values.map((v) => Math.max(0, v || 0));
        const max = Math.max(...values, 0);
        if (!labels.length || !max) {
            return empty(w, h, textColor, opts.emptyText);
        }
        const rowH = Math.min(46, (h - 4) / labels.length);
        let out = svgOpen(w, h);
        const labelW = Math.min(w * 0.34, 150);
        const plotW = w - labelW - 8;
        labels.forEach((label, i) => {
            const bw = Math.max(6, (values[i] / max) * plotW);
            const next = i + 1 < values.length ? Math.max(6, (values[i + 1] / max) * plotW) : bw * 0.85;
            const x = labelW + (plotW - bw) / 2;
            const y = i * rowH + 2;
            const nx = labelW + (plotW - next) / 2;
            const d = `M${x},${y} L${x + bw},${y} L${nx + next},${y + rowH - 3} L${nx},${y + rowH - 3} Z`;
            out += `<path class="axi_shape" data-axi-index="${i}" data-axi-series="0" d="${d}" fill="${color(palette, i, i === 0 ? item : null)}"><title>${esc(label)}: ${esc(number(values[i], item.format, opts.numberFormat))}</title></path>`;
            out += `<text x="${labelW - 8}" y="${y + rowH / 2 + 3}" font-size="11" text-anchor="end" fill="${textColor}">${esc(truncate(label, Math.floor(labelW / 6.4)))}</text>`;
            if (rowH > 16) {
                out += `<text x="${labelW + plotW / 2}" y="${y + rowH / 2 + 3}" font-size="11" text-anchor="middle" fill="#fff" font-weight="600">${esc(number(values[i], item.format, opts.numberFormat, true))}</text>`;
            }
        });
        return out + "</svg>";
    }

    function radarChart(item, data, opts) {
        const { w, h, palette, textColor, gridColor } = opts;
        const labels = data.labels || [];
        const series = data.series || [];
        if (labels.length < 3 || !series.length) {
            return empty(w, h, textColor, labels.length && labels.length < 3 ? opts.radarText : opts.emptyText);
        }
        const showLegend = item.options.show_legend && series.length > 1;
        const leg = showLegend ? legend(series, palette, item, w, textColor) : { svg: "", height: 0 };
        const cx = w / 2;
        const cy = leg.height + (h - leg.height) / 2;
        const r = Math.max(20, Math.min(w / 2 - 60, (h - leg.height) / 2 - 18));
        let max = 0;
        series.forEach((s) => (max = Math.max(max, ...s.values)));
        max = max || 1;
        let out = svgOpen(w, h) + leg.svg;
        const angle = (i) => -Math.PI / 2 + (i / labels.length) * Math.PI * 2;
        [0.25, 0.5, 0.75, 1].forEach((f) => {
            const pts = labels.map((_l, i) => `${cx + r * f * Math.cos(angle(i))},${cy + r * f * Math.sin(angle(i))}`).join(" ");
            out += `<polygon points="${pts}" fill="none" stroke="${gridColor}"/>`;
        });
        labels.forEach((label, i) => {
            const ax = cx + r * Math.cos(angle(i));
            const ay = cy + r * Math.sin(angle(i));
            out += `<line x1="${cx}" y1="${cy}" x2="${ax}" y2="${ay}" stroke="${gridColor}"/>`;
            const lx = cx + (r + 12) * Math.cos(angle(i));
            const ly = cy + (r + 12) * Math.sin(angle(i));
            const anchor = Math.abs(lx - cx) < 4 ? "middle" : lx > cx ? "start" : "end";
            out += `<text x="${lx}" y="${ly + 4}" font-size="10" text-anchor="${anchor}" fill="${textColor}">${esc(truncate(label, 16))}<title>${esc(label)}</title></text>`;
        });
        series.forEach((serie, s) => {
            const c = color(palette, s, item);
            const pts = serie.values.map((v, i) => [cx + (r * (v || 0)) / max * Math.cos(angle(i)), cy + (r * (v || 0)) / max * Math.sin(angle(i))]);
            out += `<polygon points="${pts.map((p) => p.join(",")).join(" ")}" fill="${c}" fill-opacity="0.2" stroke="${c}" stroke-width="2"/>`;
            pts.forEach((p, i) => {
                out += `<circle class="axi_shape" data-axi-index="${i}" data-axi-series="${s}" cx="${p[0]}" cy="${p[1]}" r="3.5" fill="${c}"><title>${esc(labels[i])} (${esc(serie.name)}): ${esc(number(serie.values[i], item.format, opts.numberFormat))}</title></circle>`;
            });
        });
        return out + "</svg>";
    }

    // ------------------------------------------------------------------ KPI visuals

    function kpiVisual(item, data, opts) {
        const { w, h, textColor, gridColor } = opts;
        const target = data.target || 0;
        const ratio = target ? (data.value || 0) / target : 0;
        const pct = Math.max(0, ratio);
        const c = item.color || color(opts.palette, 0);
        const style = item.kpi_style;
        if (style === "ring" || style === "gauge") {
            const size = Math.min(w, style === "gauge" ? h * 1.7 : h);
            const r = size / 2 - 10;
            const cx = w / 2;
            const cy = style === "gauge" ? h - 8 : h / 2;
            const stroke = Math.max(8, r * 0.18);
            let out = svgOpen(w, h);
            if (style === "ring") {
                const circ = 2 * Math.PI * r;
                const filled = Math.min(pct, 1) * circ;
                out += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${gridColor}" stroke-width="${stroke}"/>`;
                out += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${c}" stroke-width="${stroke}" stroke-linecap="round" stroke-dasharray="${filled} ${circ}" transform="rotate(-90 ${cx} ${cy})"/>`;
                out += `<text x="${cx}" y="${cy + 6}" text-anchor="middle" font-size="${Math.max(12, r / 2.6)}" font-weight="700" fill="${textColor}">${(pct * 100).toFixed(0)}%</text>`;
            } else {
                const arc = (f) => {
                    const a = Math.PI + Math.min(f, 1) * Math.PI;
                    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
                };
                const [sx, sy] = arc(0);
                const [ex, ey] = arc(1);
                const [px, py] = arc(pct);
                out += `<path d="M${sx},${sy} A${r},${r} 0 0 1 ${ex},${ey}" fill="none" stroke="${gridColor}" stroke-width="${stroke}" stroke-linecap="round"/>`;
                if (pct > 0) {
                    out += `<path d="M${sx},${sy} A${r},${r} 0 0 1 ${px},${py}" fill="none" stroke="${c}" stroke-width="${stroke}" stroke-linecap="round"/>`;
                }
                out += `<text x="${cx}" y="${cy - 6}" text-anchor="middle" font-size="${Math.max(12, r / 2.8)}" font-weight="700" fill="${textColor}">${(pct * 100).toFixed(0)}%</text>`;
            }
            return out + "</svg>";
        }
        return null;
    }

    // ------------------------------------------------------------------ entry points

    function chart(item, data, opts) {
        if (["line", "area", "bar", "hbar", "stacked"].includes(item.type)) {
            return axisChart(item, data, opts);
        }
        if (item.type === "pie" || item.type === "doughnut") {
            return pieChart(item, data, opts);
        }
        if (item.type === "funnel") {
            return funnelChart(item, data, opts);
        }
        if (item.type === "radar") {
            return radarChart(item, data, opts);
        }
        return "";
    }

    /**
     * A picture of a whole card (title and content) as an SVG string, for PDF export and Discuss.
     */
    function snapshot(item, opts) {
        const w = opts.w;
        const h = opts.h;
        const pad = 14;
        const head = 34;
        const inner = { ...opts, w: w - pad * 2, h: h - head - pad };
        let body = "";
        const data = item.data || {};
        const fmt = item.format;
        if (item.error) {
            body = `<text x="${pad}" y="${head + 20}" font-size="12" fill="#b91c1c">${esc(item.error)}</text>`;
        } else if (item.type === "tile" || item.type === "kpi") {
            const value = number(data.value, fmt, opts.numberFormat);
            let room = inner.w;
            if (item.type === "kpi" && data.target && (item.kpi_style === "ring" || item.kpi_style === "gauge")) {
                const vw = Math.min(inner.w * 0.5, 220);
                const visual = kpiVisual(item, data, { ...opts, w: vw, h: inner.h - 6 });
                if (visual) {
                    body += `<g transform="translate(${w - pad - vw},${head})">${visual.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "")}</g>`;
                    room = inner.w - vw - 10;
                }
            }
            const size = Math.max(18, Math.min(38, (inner.h - 10) / 1.6, (room / Math.max(value.length, 4)) * 1.6));
            body += `<text x="${pad}" y="${head + size}" font-size="${size}" font-weight="700" fill="${opts.textColor}">${esc(value)}</text>`;
            let y = head + size + 20;
            const cmp = compare(data.value, data.previous, item.compare_display);
            if (cmp) {
                const good = item.lower_is_better ? cmp.diff < 0 : cmp.diff > 0;
                body += `<text x="${pad}" y="${y}" font-size="12" fill="${cmp.diff === 0 ? opts.textColor : good ? "#15803d" : "#b91c1c"}">${esc(cmp.text)} ${esc(opts.previousText || "vs previous period")}</text>`;
                y += 18;
            }
            if (data.target) {
                const pct = Math.max(0, (data.value || 0) / data.target);
                const bw = room;
                body += `<rect x="${pad}" y="${y}" width="${bw}" height="8" rx="4" fill="${opts.gridColor}"/>`;
                body += `<rect x="${pad}" y="${y}" width="${Math.min(1, pct) * bw}" height="8" rx="4" fill="${item.color || color(opts.palette, 0)}"/>`;
                body += `<text x="${pad}" y="${y + 24}" font-size="11" fill="${opts.textColor}" opacity="0.7">${(pct * 100).toFixed(0)}% of ${esc(number(data.target, fmt, opts.numberFormat))}</text>`;
            }
        } else if (item.type === "list") {
            const rows = (data.rows || []).slice(0, Math.max(1, Math.floor((inner.h - 24) / 22)));
            const cols = data.columns || [];
            const cw = inner.w / Math.max(cols.length, 1);
            cols.forEach((col, c) => {
                body += `<text x="${pad + c * cw + (col.number ? cw - 6 : 0)}" y="${head + 14}" font-size="11" font-weight="600" text-anchor="${col.number ? "end" : "start"}" fill="${opts.textColor}">${esc(truncate(col.label, Math.floor(cw / 6.5)))}</text>`;
            });
            rows.forEach((row, r) => {
                const y = head + 36 + r * 22;
                body += `<line x1="${pad}" x2="${w - pad}" y1="${y - 15}" y2="${y - 15}" stroke="${opts.gridColor}"/>`;
                row.cells.forEach((cell, c) => {
                    const col = cols[c] || {};
                    const text = cell.number ? number(cell.value, fmt, opts.numberFormat) : cell.text;
                    body += `<text x="${pad + c * cw + (col.number ? cw - 6 : 0)}" y="${y}" font-size="11" text-anchor="${col.number ? "end" : "start"}" fill="${opts.textColor}">${esc(truncate(text, Math.floor(cw / 6.5)))}</text>`;
                });
            });
        } else if (item.type === "text") {
            const tmp = String(data.html || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
            const words = tmp.split(" ");
            let line = "";
            let y = head + 18;
            words.forEach((word) => {
                if ((line + " " + word).length * 6.6 > inner.w) {
                    body += `<text x="${pad}" y="${y}" font-size="12" fill="${opts.textColor}">${esc(line)}</text>`;
                    line = word;
                    y += 18;
                } else {
                    line = line ? line + " " + word : word;
                }
            });
            body += `<text x="${pad}" y="${y}" font-size="12" fill="${opts.textColor}">${esc(line)}</text>`;
        } else if (item.type === "todo") {
            const tasks = (data.tasks || []).slice(0, Math.max(1, Math.floor((inner.h - 10) / 22)));
            tasks.forEach((task, r) => {
                body += `<text x="${pad}" y="${head + 18 + r * 22}" font-size="12" fill="${opts.textColor}" ${task.status === "done" ? 'text-decoration="line-through" opacity="0.6"' : ""}>${esc((task.status === "done" ? "\u2713 " : "\u25cb ") + truncate(task.name, Math.floor(inner.w / 6.6)))}</text>`;
            });
        } else if (item.type === "view" || item.type === "iframe") {
            body = `<text x="${pad}" y="${head + 20}" font-size="12" fill="${opts.textColor}" opacity="0.6">${esc(opts.notPrintedText || "Not included in pictures")}</text>`;
        } else {
            const svg = chart(item, data, inner);
            body = `<g transform="translate(${pad},${head})">${svg.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "")}</g>`;
        }
        return svgOpen(w, h) +
            `<rect x="0.5" y="0.5" width="${w - 1}" height="${h - 1}" rx="10" fill="${opts.cardColor}" stroke="${opts.gridColor}"/>` +
            `<text x="${pad}" y="23" font-size="14" font-weight="600" fill="${opts.textColor}">${esc(truncate(item.name, Math.floor((w - pad * 2) / 7.5)))}</text>` +
            body + "</svg>";
    }

    function toPng(svg, w, h, scale) {
        scale = scale || 2;
        return new Promise((resolve, reject) => {
            const image = new Image();
            image.onload = () => {
                const canvas = document.createElement("canvas");
                canvas.width = w * scale;
                canvas.height = h * scale;
                const ctx = canvas.getContext("2d");
                ctx.scale(scale, scale);
                ctx.drawImage(image, 0, 0, w, h);
                resolve(canvas.toDataURL("image/png"));
            };
            image.onerror = () => reject(new Error("The picture could not be drawn."));
            image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
        });
    }

    window.AxiCharts = { esc, number, compare, color, chart, kpiVisual, snapshot, toPng };
})();
