frappe.listview_settings["G2 Demo Run"] = {
	get_indicator(doc) {
		const colors = {
			Completed: "green",
			"Completed with Errors": "orange",
			Running: "blue",
			Uninstalling: "blue",
			Failed: "red",
			Uninstalled: "gray",
			Planned: "gray",
		};
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(listview) {
		listview.page.add_inner_button(__("Generate Demo"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Generate G2 Demo Data"),
				fields: [
					{
						fieldtype: "HTML",
						options: `<p class="text-muted">${__(
							"Creates G2 Demo Foods (Pvt) Ltd with items, parties, purchases, stock, sales and POS Awesome shifts, sales, returns, offers, coupons, kitchen tickets and more. Today's shifts stay open so you can use the POS straight away."
						)}</p>`,
					},
					{ fieldname: "days", label: __("Days of POS trading"), fieldtype: "Int", default: 3 },
					{ fieldname: "sales_per_shift", label: __("Sales per shift"), fieldtype: "Int", default: 8 },
					{
						fieldname: "company",
						label: __("Use an existing company (optional)"),
						fieldtype: "Link",
						options: "Company",
					},
					{ fieldname: "close_today", label: __("Close today's shifts too"), fieldtype: "Check" },
				],
				primary_action_label: __("Generate"),
				primary_action(values) {
					frappe.call("g2_demo.api.start_install", values).then((r) => {
						d.hide();
						frappe.show_alert({ message: r.message, indicator: "blue" });
					});
				},
			});
			d.show();
		});
		listview.page.add_inner_button(__("Remove Demo"), () => {
			frappe.confirm(
				__(
					"This deletes the demo company with all its transactions (including any you added) and the records the demo created. Continue?"
				),
				() =>
					frappe.call("g2_demo.api.start_uninstall").then((r) =>
						frappe.show_alert({ message: r.message, indicator: "orange" })
					)
			);
		});
	},
};
