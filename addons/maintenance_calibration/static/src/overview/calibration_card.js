import { overviewCardRegistry } from "@maintenance_equipment_catalog/overview/equipment_overview";
import { Component } from "@odoo/owl";

const STATUS_COLORS = {
    valid: "bg-success",
    due_soon: "bg-warning",
    overdue: "bg-danger",
    at_lab: "bg-info",
    withdrawn: "bg-dark",
    pending: "bg-secondary",
    unregistered: "bg-secondary",
};

/** Calibration health on the Equipment Overview: statuses, what is due, what waits. */
export class CalibrationOverviewCard extends Component {
    static template = "maintenance_calibration.CalibrationOverviewCard";
    static props = { data: Object, open: Function };

    get calibration() {
        return this.props.data.calibration;
    }

    statusColor(key) {
        return STATUS_COLORS[key] || "bg-secondary";
    }

    percent(count) {
        const total = this.calibration.total;
        return total ? Math.round((100 * count) / total) : 0;
    }
}

overviewCardRegistry.add("calibration", { Component: CalibrationOverviewCard, sequence: 10 });
