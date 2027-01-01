/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/** "Add to Insight Dashboard" in the search panel menu: adds the current view as a dashboard item. */
export class AxiAddToDashboard extends Component {
    static template = "axs_insight_dashboard.AddToDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ open: false, dashboards: [], dashboardId: false });
        // the typed name is kept outside the reactive state so that typing never re-renders the input
        this.initialName = "";
        this.name = "";
    }

    async toggle(ev) {
        ev.stopPropagation();
        this.state.open = !this.state.open;
        if (this.state.open) {
            this.initialName = this.env.config.getDisplayName();
            this.name = this.initialName;
            const dashboards = await this.orm.searchRead("axi.dashboard", [["can_edit", "=", true]], ["name"], { order: "name" });
            this.state.dashboards = dashboards;
            this.state.dashboardId = dashboards.length ? dashboards[0].id : false;
        }
    }

    onName(ev) {
        this.name = ev.target.value;
    }

    onKey(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.name = ev.target.value;
            this.add();
        }
    }

    noop() {}

    onDashboard(ev) {
        this.state.dashboardId = parseInt(ev.target.value);
    }

    async add() {
        if (!this.state.dashboardId) {
            return;
        }
        const { domain, globalContext } = this.env.searchModel;
        const { context, groupBys, orderBy } = this.env.searchModel.getPreFavoriteValues();
        const contextToSave = {
            ...Object.fromEntries(Object.entries(globalContext).filter(([key]) => !key.startsWith("search_default_"))),
            ...context,
            orderedBy: orderBy,
            group_by: groupBys,
        };
        await this.orm.call("axi.item", "create_from_action", [this.state.dashboardId, this.name,
            this.env.config.actionId, this.env.config.viewType, domain, contextToSave]);
        const dashboard = this.state.dashboards.find((d) => d.id === this.state.dashboardId);
        this.notification.add(_t("Added to %s.").replace("%s", dashboard ? dashboard.name : ""), { type: "success" });
        this.state.open = false;
    }
}

export const axiAddToDashboardItem = {
    Component: AxiAddToDashboard,
    groupNumber: 20,
    isDisplayed: ({ config }) => config.actionType === "ir.actions.act_window" && config.actionId && config.viewType !== "form",
};

registry.category("favoriteMenu").add("axi-add-to-dashboard", { ...axiAddToDashboardItem, groupNumber: 4 }, { sequence: 11 });
