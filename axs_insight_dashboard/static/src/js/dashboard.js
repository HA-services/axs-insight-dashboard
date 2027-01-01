/** @odoo-module **/

import { Component, useProps, markup, onMounted, onWillStart, onWillUnmount, proxy } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { View } from "@web/views/view";

const MODEL = "axi.dashboard";
const ROW = 110;
const GAP = 14;
const WIDTHS = [2, 3, 4, 6, 8, 12];
const CHARTS = ["line", "area", "bar", "hbar", "stacked", "pie", "doughnut", "radar", "funnel"];
const TYPE_CHOICES = [
    ["tile", "Statistic Tile"], ["kpi", "KPI with Target"], ["bar", "Bar Chart"], ["line", "Line Chart"],
    ["area", "Area Chart"], ["hbar", "Horizontal Bar Chart"], ["stacked", "Stacked Bar Chart"], ["pie", "Pie Chart"],
    ["doughnut", "Doughnut Chart"], ["radar", "Radar Chart"], ["funnel", "Funnel"], ["list", "List"],
    ["todo", "To-Do List"], ["view", "Odoo View"], ["iframe", "Web Page"], ["text", "Text"],
];
const LANGUAGES = [["en", "English"], ["fr", "French"], ["es", "Spanish"], ["de", "German"], ["it", "Italian"],
    ["hi", "Hindi"], ["ar", "Arabic"], ["zh", "Chinese"]];

/** A native Odoo view (list, kanban, graph, pivot, calendar) inside a card. */
export class AxiViewItem extends Component {
    static template = "axs_insight_dashboard.ViewItem";
    static components = { View };
    props = useProps();

    setup() {
        this.actionService = useService("action");
        const data = this.props.item.data;
        this.viewProps = {
            resModel: data.res_model,
            type: data.view_mode,
            views: [[data.view_id || false, data.view_mode], [data.search_view_id || false, "search"]],
            domain: data.domain || [],
            context: data.context || {},
            display: { controlPanel: false },
            selectRecord: (resId) => this.openRecord(resId),
        };
        if (data.group_by && data.group_by.length) {
            this.viewProps.groupBy = data.group_by;
        }
        if (data.view_mode === "list") {
            this.viewProps.allowSelectors = false;
        }
    }

    openRecord(resId) {
        const data = this.props.item.data;
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: data.res_model,
            res_id: resId,
            views: [[data.form_view_id || false, "form"]],
        });
    }
}

export class AxiDashboard extends Component {
    static template = "axs_insight_dashboard.Dashboard";
    static components = { AxiViewItem };
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.dialogService = useService("dialog");
        this.uid = "axi_" + Math.random().toString(36).slice(2, 10);
        this.typeChoices = TYPE_CHOICES.map(([key, label]) => ({ key, label: _t(label) }));
        this.languages = LANGUAGES.map(([key, label]) => ({ key, label: _t(label) }));
        this.state = proxy({
            loading: true, busy: false, error: false,
            dashboards: [], presets: [], isManager: false, canCreate: false, ai: false,
            dashboard: null, filters: { period: { preset: "all" }, filters: {} }, items: [],
            drills: {}, pages: {}, itemBusy: {},
            edit: false, open: null, gridWidth: 1200, remote: {}, search: {},
            dialog: null, dragId: null, overId: null, resizing: null, viewKeys: {}, dragTask: null,
        });
        this.refreshTimer = null;
        this.resizeObserver = null;
        this.onDocumentClick = (ev) => {
            if (this.state.open && !ev.target.closest(".o_axi_popover, .o_axi_toggle")) {
                this.state.open = null;
            }
        };
        this.onPointerMove = (ev) => this.resizeMove(ev);
        this.onPointerUp = (ev) => this.resizeEnd(ev);
        onWillStart(async () => {
            const params = (this.props.action && this.props.action.params) || {};
            const context = (this.props.action && this.props.action.context) || {};
            await this.load(params.dashboard_id || context.active_id || false);
        });
        onMounted(() => {
            document.addEventListener("click", this.onDocumentClick, true);
            const grid = document.getElementById(this.uid);
            if (grid && window.ResizeObserver) {
                this.resizeObserver = new ResizeObserver((entries) => {
                    const width = Math.round(entries[0].contentRect.width);
                    if (width && Math.abs(width - this.state.gridWidth) > 4) {
                        this.state.gridWidth = width;
                    }
                });
                this.resizeObserver.observe(grid);
                this.state.gridWidth = grid.clientWidth || this.state.gridWidth;
            }
            this.startTimer();
        });
        onWillUnmount(() => {
            document.removeEventListener("click", this.onDocumentClick, true);
            window.removeEventListener("pointermove", this.onPointerMove);
            window.removeEventListener("pointerup", this.onPointerUp);
            if (this.resizeObserver) {
                this.resizeObserver.disconnect();
            }
            clearInterval(this.refreshTimer);
        });
    }

    // ------------------------------------------------------------------ loading

    async load(dashboardId, filters) {
        this.state.busy = true;
        try {
            const result = await this.orm.call(MODEL, "get_dashboard", [dashboardId || false, filters || null]);
            this.state.dashboards = result.dashboards;
            this.state.presets = result.presets;
            this.state.isManager = result.is_manager;
            this.state.canCreate = result.can_create;
            this.state.ai = result.ai;
            this.state.dashboard = result.dashboard || null;
            this.state.items = result.items || [];
            this.state.filters = result.state || { period: { preset: "all" }, filters: {} };
            this.state.drills = {};
            this.state.pages = {};
            this.state.error = false;
            this.prepareRemote();
        } catch (error) {
            this.state.error = (error && error.data && error.data.message) || _t("The dashboard could not be loaded.");
        } finally {
            this.state.loading = false;
            this.state.busy = false;
        }
        this.startTimer();
    }

    prepareRemote() {
        const remote = {};
        for (const flt of (this.state.dashboard && this.state.dashboard.filters) || []) {
            remote[flt.id] = flt.options.slice();
        }
        this.state.remote = remote;
    }

    async reloadItems(ids) {
        if (!this.state.dashboard) {
            return;
        }
        const targets = ids || this.state.items.map((item) => item.id);
        for (const id of targets) {
            this.state.itemBusy[id] = true;
        }
        try {
            const payloads = await this.orm.call(MODEL, "get_items", [[this.state.dashboard.id], targets,
                this.state.filters, this.state.drills, this.state.pages]);
            const byId = Object.fromEntries(payloads.map((p) => [p.id, p]));
            this.state.items = this.state.items.map((item) => byId[item.id] || item);
            for (const id of targets) {
                if (byId[id] && byId[id].type === "view") {
                    this.state.viewKeys[id] = (this.state.viewKeys[id] || 0) + 1;
                }
            }
        } finally {
            for (const id of targets) {
                this.state.itemBusy[id] = false;
            }
        }
    }

    async refresh() {
        await this.load(this.state.dashboard && this.state.dashboard.id, this.state.filters);
        for (const key of Object.keys(this.state.viewKeys)) {
            this.state.viewKeys[key] += 1;
        }
    }

    startTimer() {
        clearInterval(this.refreshTimer);
        const seconds = this.state.dashboard && this.state.dashboard.refresh_interval;
        if (seconds) {
            this.refreshTimer = setInterval(() => {
                if (!document.hidden && !this.state.edit && !this.state.dialog && !this.state.busy) {
                    this.reloadItems();
                }
            }, Math.max(10, seconds) * 1000);
        }
    }

    async saveFilters() {
        if (this.state.dashboard) {
            await this.orm.call(MODEL, "save_state", [[this.state.dashboard.id], this.state.filters]);
        }
    }

    // ------------------------------------------------------------------ header

    toggle(name) {
        this.state.open = this.state.open === name ? null : name;
    }

    async switchDashboard(ev) {
        const id = parseInt(ev.target.value);
        this.state.edit = false;
        await this.load(id);
    }

    async toggleFavorite() {
        const id = this.state.dashboard.id;
        const favorite = await this.orm.call(MODEL, "toggle_favorite", [[id]]);
        this.state.dashboard.is_favorite = favorite;
        const entry = this.state.dashboards.find((d) => d.id === id);
        if (entry) {
            entry.favorite = favorite;
        }
    }

    get periodLabel() {
        const period = this.state.filters.period || {};
        if (period.preset === "custom") {
            return `${period.start || "..."} - ${period.end || "..."}`;
        }
        if (!period.preset || period.preset === "all") {
            return _t("All Time");
        }
        const found = this.state.presets.find((p) => p.key === period.preset);
        return found ? found.label : period.preset;
    }

    get presetGroups() {
        const keys = this.state.presets.map((p) => p.key);
        const pick = (filter) => this.state.presets.filter((p) => filter(p.key));
        return [
            { label: _t("Days and weeks"), items: pick((k) => /day|week/.test(k) && !/last_\d|next_\d/.test(k)) },
            { label: _t("Months and quarters"), items: pick((k) => /month|quarter/.test(k) && !/last_12/.test(k)) },
            { label: _t("Years"), items: pick((k) => /year/.test(k)) },
            { label: _t("Rolling"), items: pick((k) => /^(last|next)_\d/.test(k)) },
        ].filter((g) => g.items.length && keys.length);
    }

    async setPreset(key) {
        this.state.filters.period = { preset: key };
        this.state.open = null;
        this.state.drills = {};
        await this.reloadItems();
        await this.saveFilters();
    }

    async setCustom(ev, which) {
        const period = Object.assign({}, this.state.filters.period, { preset: "custom" });
        period[which] = ev.target.value || false;
        this.state.filters.period = period;
        if (period.start || period.end) {
            this.state.drills = {};
            await this.reloadItems();
            await this.saveFilters();
        }
    }

    filterValues(flt) {
        return this.state.filters.filters[String(flt.id)] || [];
    }

    filterLabel(flt) {
        const values = this.filterValues(flt);
        if (!values.length) {
            return flt.name;
        }
        const options = this.state.remote[flt.id] || flt.options;
        const names = values.map((v) => {
            const found = options.find((o) => String(o.id) === String(v));
            return found ? found.name : v;
        });
        return `${flt.name}: ${names.length > 2 ? names.length + " " + _t("selected") : names.join(", ")}`;
    }

    isChosen(flt, option) {
        return this.filterValues(flt).some((v) => String(v) === String(option.id));
    }

    async chooseFilter(flt, option) {
        let values = this.filterValues(flt).slice();
        if (this.isChosen(flt, option)) {
            values = values.filter((v) => String(v) !== String(option.id));
        } else if (flt.multiple) {
            values.push(option.id);
        } else {
            values = [option.id];
            this.state.open = null;
        }
        const filters = Object.assign({}, this.state.filters.filters);
        if (values.length) {
            filters[String(flt.id)] = values;
        } else {
            delete filters[String(flt.id)];
        }
        this.state.filters.filters = filters;
        this.state.drills = {};
        await this.reloadItems();
        await this.saveFilters();
    }

    async clearFilter(flt) {
        const filters = Object.assign({}, this.state.filters.filters);
        delete filters[String(flt.id)];
        this.state.filters.filters = filters;
        this.state.open = null;
        await this.reloadItems();
        await this.saveFilters();
    }

    async searchFilter(flt, ev) {
        const text = ev.target.value;
        this.state.search[flt.id] = text;
        const found = await this.orm.call("axi.filter", "search_options", [[flt.id], text]);
        const chosen = (this.state.remote[flt.id] || []).filter((o) => this.isChosen(flt, o));
        const ids = new Set(found.map((o) => String(o.id)));
        this.state.remote[flt.id] = chosen.filter((o) => !ids.has(String(o.id))).concat(found);
    }

    // ------------------------------------------------------------------ layout

    get isSmall() {
        return this.state.gridWidth < 760;
    }

    cardStyle(item) {
        const w = this.isSmall ? 12 : parseInt(item.width);
        const accent = item.color ? ` --axi-accent: ${item.color};` : "";
        return `grid-column: span ${w}; grid-row: span ${parseInt(item.height)};${accent}`;
    }

    cardSize(item) {
        const columns = this.isSmall ? 12 : parseInt(item.width);
        const h = parseInt(item.height);
        const colWidth = (this.state.gridWidth - GAP * 11) / 12;
        const width = colWidth * columns + GAP * (columns - 1);
        const height = ROW * h + GAP * (h - 1);
        return { w: Math.max(120, Math.floor(width - 28)), h: Math.max(40, Math.floor(height - 56)) };
    }

    get rootStyle() {
        const d = this.state.dashboard;
        if (!d) {
            return "";
        }
        const palette = (d.palette || []).map((c, i) => `--axi-c${i}: ${c};`).join(" ");
        if (d.theme === "custom") {
            return `--axi-bg: ${d.colors.background}; --axi-card: ${d.colors.card}; --axi-text: ${d.colors.text}; ${palette}`;
        }
        return palette;
    }

    get chartColors() {
        const d = this.state.dashboard || {};
        const dark = d.theme === "dark";
        const custom = d.theme === "custom";
        return {
            palette: d.palette || [],
            textColor: custom ? d.colors.text : dark ? "#e2e8f0" : "#1f2937",
            cardColor: custom ? d.colors.card : dark ? "#1e293b" : "#ffffff",
            gridColor: dark ? "#334155" : "#e5e7eb",
            numberFormat: d.number_format || "short",
            emptyText: _t("No data for this period"),
            radarText: _t("A radar chart needs at least 3 groups"),
            totalText: _t("Total"),
            previousText: _t("vs previous period"),
            notPrintedText: _t("Not included in pictures"),
        };
    }

    chartSvg(item) {
        const size = this.cardSize(item);
        const drillBar = item.data && item.data.drill && item.data.drill.depth ? 26 : 0;
        return markup(window.AxiCharts.chart(item, item.data, Object.assign({}, this.chartColors,
            { w: size.w, h: Math.max(60, size.h - drillBar) })));
    }

    kpiSvg(item) {
        const size = this.cardSize(item);
        const svg = window.AxiCharts.kpiVisual(item, item.data, Object.assign({}, this.chartColors,
            { w: Math.min(size.w, 220), h: Math.max(50, size.h - 54) }));
        return svg ? markup(svg) : false;
    }

    format(item, value, compact) {
        return window.AxiCharts.number(value, item.format, this.state.dashboard.number_format, compact);
    }

    compareInfo(item) {
        if (item.compare === "target" || !item.data || !("previous" in item.data)) {
            return null;
        }
        const cmp = window.AxiCharts.compare(item.data.value || 0, item.data.previous, item.compare_display);
        if (!cmp) {
            return null;
        }
        const good = cmp.diff === 0 ? null : item.lower_is_better ? cmp.diff < 0 : cmp.diff > 0;
        return { text: cmp.text, direction: cmp.direction, cls: good === null ? "" : good ? "o_axi_good" : "o_axi_bad",
            previous: this.format(item, item.data.previous) };
    }

    progress(item) {
        const target = item.data && item.data.target;
        if (!target) {
            return null;
        }
        const pct = Math.max(0, (item.data.value || 0) / target);
        return { pct: Math.round(pct * 100), width: Math.min(100, pct * 100), target: this.format(item, target) };
    }

    textHtml(item) {
        // the text of the item is an HTML field sanitized by the server
        return markup(item.data.html || "");
    }

    isSize(item, key, value) {
        return item[key] === String(value);
    }

    isNarrow(item) {
        return parseInt(item.width) <= 2;
    }

    isChannel(channel) {
        return String(channel.id) === String(this.state.dialog.channel);
    }

    customMode() {
        this.state.filters.period = Object.assign({}, this.state.filters.period, { preset: "custom" });
    }

    iconClass(item) {
        return item.icon.fa;
    }

    isChart(item) {
        return CHARTS.includes(item.type);
    }

    toggleEdit() {
        this.state.edit = !this.state.edit;
        this.state.open = null;
    }

    onDragStart(ev, item) {
        if (!this.state.edit) {
            return;
        }
        this.state.dragId = item.id;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", String(item.id));
    }

    onDragOver(ev, item) {
        if (!this.state.edit || !this.state.dragId) {
            return;
        }
        ev.preventDefault();
        this.state.overId = item.id;
    }

    async onDrop(ev, item) {
        if (!this.state.edit || !this.state.dragId) {
            return;
        }
        ev.preventDefault();
        const items = this.state.items.slice();
        const from = items.findIndex((i) => i.id === this.state.dragId);
        const to = items.findIndex((i) => i.id === item.id);
        this.state.dragId = null;
        this.state.overId = null;
        if (from < 0 || to < 0 || from === to) {
            return;
        }
        const [moved] = items.splice(from, 1);
        items.splice(to, 0, moved);
        this.state.items = items;
        await this.saveLayout();
    }

    onDragEnd() {
        this.state.dragId = null;
        this.state.overId = null;
    }

    async moveItem(item, step) {
        const items = this.state.items.slice();
        const from = items.findIndex((i) => i.id === item.id);
        const to = Math.max(0, Math.min(items.length - 1, from + step));
        if (from === to) {
            return;
        }
        const [moved] = items.splice(from, 1);
        items.splice(to, 0, moved);
        this.state.items = items;
        await this.saveLayout();
    }

    resizeStart(ev, item) {
        ev.preventDefault();
        ev.stopPropagation();
        this.state.resizing = { id: item.id, x: ev.clientX, y: ev.clientY, w: parseInt(item.width), h: parseInt(item.height) };
        window.addEventListener("pointermove", this.onPointerMove);
        window.addEventListener("pointerup", this.onPointerUp);
    }

    resizeMove(ev) {
        const r = this.state.resizing;
        if (!r) {
            return;
        }
        const colWidth = (this.state.gridWidth - GAP * 11) / 12 + GAP;
        const wanted = r.w + Math.round((ev.clientX - r.x) / colWidth);
        const width = WIDTHS.reduce((best, w) => (Math.abs(w - wanted) < Math.abs(best - wanted) ? w : best), WIDTHS[0]);
        const height = Math.max(1, Math.min(4, r.h + Math.round((ev.clientY - r.y) / (ROW + GAP))));
        const item = this.state.items.find((i) => i.id === r.id);
        if (item && (String(width) !== item.width || String(height) !== item.height)) {
            item.width = String(width);
            item.height = String(height);
        }
    }

    async resizeEnd() {
        window.removeEventListener("pointermove", this.onPointerMove);
        window.removeEventListener("pointerup", this.onPointerUp);
        const r = this.state.resizing;
        this.state.resizing = null;
        if (r) {
            await this.saveLayout();
        }
    }

    async setSize(item, key, value) {
        item[key] = String(value);
        this.state.open = null;
        await this.saveLayout();
    }

    async saveLayout() {
        const layout = this.state.items.map((i) => ({ id: i.id, width: i.width, height: i.height }));
        await this.orm.call(MODEL, "save_layout", [[this.state.dashboard.id], layout]);
    }

    // ------------------------------------------------------------------ items

    openForm(resModel, resId, context, onClose, name) {
        this.state.open = null;
        const names = { "axi.item": _t("Dashboard Item"), "axi.todo": _t("Task"), "axi.dashboard": _t("Dashboard Settings") };
        return this.actionService.doAction({
            type: "ir.actions.act_window", res_model: resModel, res_id: resId || false, name: name || names[resModel],
            views: [[false, "form"]], target: "new", context: context || {},
        }, { onClose: onClose || (() => this.refresh()) });
    }

    addItem(type) {
        this.openForm("axi.item", false, { default_dashboard_id: this.state.dashboard.id, default_type: type,
            default_sequence: 10000 });
    }

    editItem(item) {
        this.openForm("axi.item", item.id);
    }

    editDashboard() {
        this.openForm(MODEL, this.state.dashboard.id);
    }

    newDashboard() {
        this.openForm(MODEL, false, {}, async () => {
            const id = await this.orm.call(MODEL, "last_created", []);
            await this.load(id || (this.state.dashboard && this.state.dashboard.id));
        });
    }

    async duplicateItem(item) {
        this.state.open = null;
        await this.orm.call("axi.item", "duplicate", [[item.id]]);
        await this.refresh();
    }

    copyItem(item) {
        this.state.open = null;
        this.actionService.doAction("axs_insight_dashboard.action_axi_copy_wizard", {
            additionalContext: { default_item_ids: [item.id] },
            onClose: () => this.refresh(),
        });
    }

    deleteItem(item) {
        this.state.open = null;
        this.dialogService.add(ConfirmationDialog, {
            title: _t("Delete"),
            body: _t("Delete the item \"%s\"?").replace("%s", item.name),
            confirm: async () => {
                await this.orm.unlink("axi.item", [item.id]);
                this.state.items = this.state.items.filter((i) => i.id !== item.id);
            },
            cancel: () => {},
        });
    }

    async exportItem(item) {
        this.state.open = null;
        const url = await this.orm.call("axi.item", "export_xlsx", [[item.id], this.state.filters,
            this.state.drills[item.id] || []]);
        window.location.href = url;
    }

    snapshotOptions(item, scale) {
        const size = this.cardSize(item);
        return Object.assign({}, this.chartColors, { w: Math.round(size.w + 28), h: Math.round(size.h + 56) });
    }

    async itemPng(item) {
        const opts = this.snapshotOptions(item);
        const svg = window.AxiCharts.snapshot(item, opts);
        return window.AxiCharts.toPng(svg, opts.w, opts.h, 2);
    }

    async printItems(items, title) {
        this.state.busy = true;
        try {
            const cards = [];
            for (const item of items) {
                cards.push({ name: item.name, width: this.isSmall ? "12" : item.width, image: await this.itemPng(item) });
            }
            const url = await this.orm.call(MODEL, "export_pdf", [[this.state.dashboard.id], cards, title || false]);
            window.location.href = url;
        } catch (error) {
            this.notification.add(_t("The PDF could not be created."), { type: "danger" });
            throw error;
        } finally {
            this.state.busy = false;
        }
    }

    async printDashboard() {
        this.state.open = null;
        await this.printItems(this.state.items, false);
    }

    async printItem(item) {
        this.state.open = null;
        await this.printItems([item], item.name);
    }

    async shareToDiscuss(item) {
        this.state.open = null;
        const channels = await this.orm.call("axi.item", "channel_choices", []);
        if (!channels.length) {
            this.notification.add(_t("Join a Discuss channel first."), { type: "warning" });
            return;
        }
        this.state.dialog = { kind: "discuss", item, channels, channel: channels[0].id, note: "", busy: false };
    }

    async postToDiscuss() {
        const dialog = this.state.dialog;
        dialog.busy = true;
        try {
            const image = await this.itemPng(dialog.item);
            await this.orm.call("axi.item", "post_to_channel", [[dialog.item.id], parseInt(dialog.channel), image, dialog.note]);
            this.notification.add(_t("Posted to Discuss."), { type: "success" });
            this.state.dialog = null;
        } finally {
            if (this.state.dialog) {
                this.state.dialog.busy = false;
            }
        }
    }

    closeDialog() {
        this.state.dialog = null;
    }

    dialogInput(ev, key) {
        this.state.dialog[key] = ev.target.value;
    }

    // ------------------------------------------------------------------ clicks and drill-down

    async openRecords(item, domain, drill) {
        if (!item.clickable) {
            return;
        }
        const action = await this.orm.call("axi.item", "open_records", [[item.id], this.state.filters,
            domain || [], drill || this.state.drills[item.id] || []]);
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    async onChartClick(ev, item) {
        const shape = ev.target.closest("[data-axi-index]");
        if (!shape || !item.clickable || this.state.edit) {
            return;
        }
        const index = parseInt(shape.dataset.axiIndex);
        const series = parseInt(shape.dataset.axiSeries || "0");
        const data = item.data;
        let domain = (data.domains && data.domains[index]) || [];
        const seriesDomain = (data.series_domains && data.series_domains[series]) || [];
        if (data.series && data.series.length > 1 && seriesDomain.length) {
            domain = ["&"].concat(this.wrap(domain), this.wrap(seriesDomain));
        }
        await this.drillOrOpen(item, domain, data.labels[index]);
    }

    wrap(domain) {
        if (!domain.length) {
            return [[1, "=", 1]];
        }
        const leaves = domain.filter((leaf) => !["&", "|", "!"].includes(leaf));
        if (leaves.length === domain.length && domain.length > 1) {
            return Array(domain.length - 1).fill("&").concat(domain);
        }
        return domain;
    }

    async drillOrOpen(item, domain, label) {
        const drill = item.data.drill;
        if (drill && drill.can_drill) {
            const path = (this.state.drills[item.id] || []).concat([{ domain, label }]);
            this.state.drills[item.id] = path;
            await this.reloadItems([item.id]);
        } else {
            await this.openRecords(item, domain);
        }
    }

    async drillBack(item, depth) {
        this.state.drills[item.id] = (this.state.drills[item.id] || []).slice(0, depth);
        await this.reloadItems([item.id]);
    }

    async onRowClick(item, row) {
        if (this.state.edit) {
            return;
        }
        if (row.id && item.source === "model") {
            const data = await this.orm.call("axi.item", "open_records", [[item.id], this.state.filters,
                [["id", "=", row.id]], this.state.drills[item.id] || []]);
            if (data) {
                await this.actionService.doAction({
                    type: "ir.actions.act_window", res_model: data.res_model, res_id: row.id,
                    views: [[false, "form"]], target: "current",
                });
            }
        } else if (row.domain) {
            await this.drillOrOpen(item, row.domain, row.cells[0].text);
        }
    }

    async setPage(item, step) {
        const page = Math.max(0, (this.state.pages[item.id] || 0) + step);
        this.state.pages[item.id] = page;
        await this.reloadItems([item.id]);
    }

    pageInfo(item) {
        const d = item.data;
        if (!d || !d.total || d.grouped) {
            return null;
        }
        const start = d.page * d.page_size + 1;
        const end = Math.min(d.total, (d.page + 1) * d.page_size);
        return { text: `${start}-${end} / ${d.total}`, prev: d.page > 0, next: end < d.total };
    }

    cellText(item, cell) {
        return cell.number ? this.format(item, cell.value) : cell.text;
    }

    // ------------------------------------------------------------------ to-do

    todoColumns(item) {
        const tasks = item.data.tasks || [];
        return (item.data.statuses || []).map((s) => ({ key: s.key, label: s.label,
            tasks: tasks.filter((t) => t.status === s.key) }));
    }

    async todoInput(ev, item) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        const name = ev.target.value.trim();
        if (!name) {
            return;
        }
        ev.target.value = "";
        await this.orm.call("axi.todo", "add_task", [item.id, name, "public"]);
        await this.reloadItems([item.id]);
    }

    async toggleTask(item, task) {
        await this.orm.call("axi.todo", "set_status", [[task.id], task.status === "done" ? "todo" : "done"]);
        await this.reloadItems([item.id]);
    }

    editTask(item, task) {
        this.openForm("axi.todo", task.id, {}, () => this.reloadItems([item.id]));
    }

    onTaskDragStart(ev, task) {
        ev.stopPropagation();
        this.state.dragTask = task.id;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", "task:" + task.id);
    }

    onTaskDragOver(ev) {
        if (this.state.dragTask) {
            ev.preventDefault();
            ev.stopPropagation();
        }
    }

    async onTaskDrop(ev, item, status, beforeTask) {
        if (!this.state.dragTask) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const taskId = this.state.dragTask;
        this.state.dragTask = null;
        const tasks = (item.data.tasks || []).filter((t) => t.id !== taskId && (!status || t.status === status));
        let index = beforeTask ? tasks.findIndex((t) => t.id === beforeTask.id) : tasks.length;
        if (index < 0) {
            index = tasks.length;
        }
        const ordered = tasks.map((t) => t.id);
        ordered.splice(index, 0, taskId);
        await this.orm.call("axi.todo", "move_task", [taskId, status || false, ordered]);
        await this.reloadItems([item.id]);
    }

    // ------------------------------------------------------------------ dashboard actions

    async runAction(method) {
        this.state.open = null;
        const action = await this.orm.call(MODEL, method, [[this.state.dashboard.id]]);
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    openWizard(xmlid, context) {
        this.state.open = null;
        this.actionService.doAction(xmlid, { additionalContext: context || {} });
    }

    buildItems() {
        this.openWizard("axs_insight_dashboard.action_axi_quick_build",
            { default_mode: "items", default_dashboard_id: this.state.dashboard.id });
    }

    async saveDefaults() {
        this.state.open = null;
        await this.orm.call(MODEL, "save_default_state", [[this.state.dashboard.id], this.state.filters]);
        this.notification.add(_t("The current period and filters are now the defaults of the dashboard."), { type: "success" });
    }

    async copyLink() {
        this.state.open = null;
        const url = this.state.dashboard.share_url;
        try {
            await navigator.clipboard.writeText(url);
            this.notification.add(_t("Public link copied."), { type: "success" });
        } catch {
            this.notification.add(url, { type: "info", title: _t("Public link") });
        }
    }

    fullscreen() {
        this.state.open = null;
        const root = document.getElementById(this.uid + "_root");
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else if (root && root.requestFullscreen) {
            root.requestFullscreen();
        }
    }

    openSummary() {
        this.state.open = null;
        this.state.dialog = { kind: "summary", level: "brief", language: "en", html: false, pdf: false, busy: false };
    }

    async generateSummary() {
        const dialog = this.state.dialog;
        dialog.busy = true;
        try {
            const result = await this.orm.call("axi.ai", "summarize", [this.state.dashboard.id, this.state.filters,
                dialog.level, dialog.language]);
            dialog.html = markup(result.html);
            dialog.pdf = result.pdf;
        } finally {
            dialog.busy = false;
        }
    }
}

registry.category("actions").add("axi_dashboard", AxiDashboard);
