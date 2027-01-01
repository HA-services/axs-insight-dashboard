/** @odoo-module **/

import { Component, useProps, markup, onMounted, onPatched, onWillUnmount, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const FIELDS = ["type", "source", "model_id", "aggregate", "measure_field_id", "domain", "date_field_id",
    "period_mode", "own_period", "group_field_id", "group_interval", "subgroup_field_id", "subgroup_interval",
    "sort", "limit", "show_others", "compare", "compare_display", "lower_is_better", "target_text", "kpi_style",
    "tile_style", "show_values", "show_legend", "cumulative", "smooth", "color", "icon", "unit", "currency_id",
    "prefix", "suffix", "multiplier", "decimals", "number_format", "page_size", "order_field_id", "order_desc",
    "label_column", "value_columns", "file_sheet", "file_header", "name", "dashboard_id", "width", "height"];

function plain(value) {
    if (Array.isArray(value)) {
        return value.length ? value[0] : false;
    }
    if (value && typeof value === "object") {
        if ("id" in value) {
            return value.id || false;
        }
        if ("resId" in value) {
            return value.resId || false;
        }
        return false;
    }
    return value === undefined ? false : value;
}

/** Live preview of a dashboard item in its form, refreshed when the settings change. */
export class AxiItemPreview extends Component {
    static template = "axs_insight_dashboard.ItemPreview";
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ payload: null, loading: false, error: false });
        this.lastSignature = null;
        this.timer = null;
        onMounted(() => this.schedule());
        onPatched(() => this.schedule());
        onWillUnmount(() => clearTimeout(this.timer));
    }

    get values() {
        const data = this.props.record.data;
        const values = {};
        for (const name of FIELDS) {
            if (name in data) {
                values[name] = plain(data[name]);
            }
        }
        return values;
    }

    get signature() {
        return JSON.stringify(this.values);
    }

    schedule() {
        const signature = this.signature;
        if (signature === this.lastSignature) {
            return;
        }
        this.lastSignature = signature;
        clearTimeout(this.timer);
        this.timer = setTimeout(() => this.fetch(), 450);
    }

    async fetch() {
        this.state.loading = true;
        try {
            this.state.payload = await this.orm.call("axi.item", "preview", [this.values, this.props.record.resId || false]);
            this.state.error = false;
        } catch (error) {
            this.state.error = (error && error.data && error.data.message) || "";
        } finally {
            this.state.loading = false;
        }
    }

    get chartOptions() {
        return { w: 640, h: 220, palette: (this.state.payload && this.state.payload.palette) || [], textColor: "#1f2937",
            cardColor: "#ffffff", gridColor: "#e5e7eb", numberFormat: (this.state.payload && this.state.payload.number_format) || "short",
            emptyText: "No data for this period", radarText: "A radar chart needs at least 3 groups", totalText: "Total" };
    }

    get kind() {
        const p = this.state.payload;
        if (!p) {
            return "none";
        }
        if (p.error) {
            return "error";
        }
        if (["tile", "kpi"].includes(p.type)) {
            return "value";
        }
        if (["line", "area", "bar", "hbar", "stacked", "pie", "doughnut", "radar", "funnel"].includes(p.type)) {
            return "chart";
        }
        if (p.type === "list") {
            return "list";
        }
        return "other";
    }

    get svg() {
        const p = this.state.payload;
        return markup(window.AxiCharts.chart(p, p.data, this.chartOptions));
    }

    get value() {
        const p = this.state.payload;
        return window.AxiCharts.number(p.data.value, p.format, this.chartOptions.numberFormat);
    }

    cell(cell) {
        const p = this.state.payload;
        return cell.number ? window.AxiCharts.number(cell.value, p.format, this.chartOptions.numberFormat) : cell.text;
    }
}

export const axiItemPreview = { component: AxiItemPreview };

registry.category("view_widgets").add("axi_item_preview", axiItemPreview);
