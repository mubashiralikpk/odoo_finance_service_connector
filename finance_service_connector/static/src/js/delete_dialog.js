/** @odoo-module **/
// Customer invoices: "Delete" on a draft moves it to the archive of deleted drafts (as in the
// Pitstop CRM) instead of destroying it. The confirmation says so instead of "gone forever".
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { ListController } from "@web/views/list/list_controller";

const CUSTOMER_TYPES = ["out_invoice", "out_refund"];

function archiveDialogProps(props) {
    return {
        ...props,
        title: _t("Delete draft invoice?"),
        body: _t(
            "The draft is not destroyed: it is moved to the archive of deleted drafts (filter \"Deleted drafts\") " +
            "and can be restored there. The deletion is recorded in the GoBD audit log. " +
            "Issued invoices can never be deleted; cancel them with \"Cancel invoice\"."
        ),
        confirmLabel: _t("Delete draft"),
        cancelLabel: _t("Keep it"),
    };
}

patch(FormController.prototype, {
    get deleteConfirmationDialogProps() {
        const props = super.deleteConfirmationDialogProps;
        const root = this.model.root;
        if (root.resModel === "account.move" && CUSTOMER_TYPES.includes(root.data.move_type)) {
            return archiveDialogProps(props);
        }
        return props;
    },
});

patch(ListController.prototype, {
    get deleteConfirmationDialogProps() {
        const props = super.deleteConfirmationDialogProps;
        const root = this.model.root;
        const moveType = this.props.context && this.props.context.default_move_type;
        const selected = root.selection || [];
        // the list may not load move_type: fall back to the action's move type
        const customer = selected.length
            ? selected.every((r) => CUSTOMER_TYPES.includes(r.data.move_type || moveType))
            : CUSTOMER_TYPES.includes(moveType);
        if (root.resModel === "account.move" && customer) {
            return archiveDialogProps(props);
        }
        return props;
    },
});
