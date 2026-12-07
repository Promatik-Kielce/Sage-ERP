import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { Component, onWillStart, useState } from "@odoo/owl";

/**
 * Cards added to the overview by other modules: { Component, sequence }.
 * Each card receives the data of `get_overview_data` and the `open` callback.
 */
export const overviewCardRegistry = registry.category("maintenance_equipment_catalog.overview_cards");

export class EquipmentOverview extends Component {
    static template = "maintenance_equipment_catalog.EquipmentOverview";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, query: "", results: null });
        // the debounced callback is called without `this`: bind it explicitly
        this.debouncedSearch = useDebounced((query) => this.search(query), 250);
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("maintenance.equipment", "get_overview_data", []);
    }

    get cards() {
        return overviewCardRegistry
            .getEntries()
            .map(([key, card]) => ({ key, ...card }))
            .sort((a, b) => (a.sequence || 100) - (b.sequence || 100));
    }

    get searchPlaceholder() {
        return _t("Search an item, serial or registration number, or a person");
    }

    /**
     * Open the standard views for a dashboard element (computed by the server so that
     * the domain and the sidebar selection are applied).
     */
    async open(kind, resId = false) {
        const action = await this.orm.call("maintenance.equipment", "get_overview_action", [kind, resId]);
        return this.action.doAction(action);
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value;
        if (this.state.query.trim().length < 2) {
            this.state.results = null;
            return;
        }
        this.debouncedSearch(this.state.query);
    }

    async search(query) {
        const results = await this.orm.call("maintenance.equipment", "search_overview", [query.trim()]);
        if (query === this.state.query) {
            this.state.results = results;
        }
    }

    percent(part, total) {
        return total ? Math.round((100 * part) / total) : 0;
    }
}

registry.category("actions").add("maintenance_equipment_catalog.overview", EquipmentOverview);
