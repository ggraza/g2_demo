"""POS Awesome masters and the two POS Profiles.

G2 Demo Retail      bakery + mini-mart counter: supermarket features (manager PIN,
                    cash drawer, pickups, voids, deals, markdowns, gift cards, quick
                    keys, shelf labels, hotkeys, wallet QR), offline mode, scale
                    barcodes, exchange / replacement, delivery charges, offers, coupons
G2 Demo Restaurant  fine dining: service zones and tables, order types, KOT to kitchen
                    production units, queue tickets, courses, modifiers, allergens,
                    reservations, guest feedback, inclusive GST
"""

import frappe
from frappe.utils import add_days, cint, getdate, nowdate

from g2_demo.config import data
from g2_demo.generators.utils import demo_dates, insert, start_date, tree_parent

RETAIL = "G2 Demo Retail"
RESTAURANT = "G2 Demo Restaurant"


def has_field(doctype, field):
	return frappe.get_meta(doctype).has_field(field)


def only_known(doctype, values: dict) -> dict:
	"""Drop fields the site's doctype does not have (older or newer POS Awesome)."""
	meta = frappe.get_meta(doctype)
	return {k: v for k, v in values.items() if k in ("doctype", "__newname", "name") or meta.has_field(k)}


# ---------------------------------------------------------------------- basics
def setup_denominations(run):
	run.cache.denominations = []
	for name, _value, kind in data.DENOMINATIONS:
		if not frappe.db.exists("Mode of Denomination", name):
			run.ensure(
				f"pos:denomination:{name}",
				lambda name=name, kind=kind: insert(
					{"doctype": "Mode of Denomination", "mode_of_denomination": name, "type": kind}
				),
			)
		if frappe.db.exists("Mode of Denomination", name):
			run.cache.denominations.append(name)


def setup_order_types(run):
	run.cache.order_types = {}
	for name, flags in (
		("Dine In", {"is_table_required": 1}),
		("Take Away", {"is_take_away": 1}),
		("Delivery", {"is_delivery": 1}),
	):
		if not frappe.db.exists("Order Type", name):
			run.ensure(
				f"pos:order-type:{name}",
				lambda name=name, flags=flags: insert({"doctype": "Order Type", "order_type": name, **flags}),
			)
		if frappe.db.exists("Order Type", name):
			run.cache.order_types[name] = name


def make_tree(run, doctype, name_field, parent_field, group_name, leaves, extra=None):
	"""A demo group node (under the site's root) with leaf nodes."""
	root = tree_parent(run, doctype, parent_field, f"All {doctype}s", name_field)
	group = (
		group_name
		if frappe.db.exists(doctype, group_name)
		else run.ensure(
			f"pos:tree:{doctype}:{group_name}",
			lambda: insert({"doctype": doctype, name_field: group_name, parent_field: root, "is_group": 1}),
		)
	)
	out = []
	for leaf in leaves:
		if frappe.db.exists(doctype, leaf):
			out.append(leaf)
			continue
		n = run.ensure(
			f"pos:tree:{doctype}:{leaf}",
			lambda leaf=leaf: insert(
				{"doctype": doctype, name_field: leaf, parent_field: group, "is_group": 0, **(extra or {})}
			),
		)
		if n:
			out.append(n)
	return out


def setup_restaurant_layout(run):
	zones = make_tree(
		run,
		"Service Zone",
		"service_zone",
		"parent_service_zone",
		"G2 Demo Restaurant Zones",
		["G2 Ground Floor Hall", "G2 Family Hall", "G2 Rooftop"],
	)
	run.cache.zones = zones
	make_tree(
		run,
		"Restaurant Floor",
		"restaurant_floor",
		"parent_restaurant_floor",
		"G2 Demo Floors",
		["G2 Ground Floor", "G2 First Floor", "G2 Roof"],
	)
	make_tree(
		run,
		"Station",
		"station",
		"parent_station",
		"G2 Demo Stations",
		["G2 Counter 1", "G2 Counter 2", "G2 Kitchen Pass"],
	)
	make_tree(
		run,
		"Item Group Head",
		"item_group_head",
		"parent_item_group_head",
		"G2 Demo Heads",
		["G2 Food", "G2 Non-Food"],
	)
	make_tree(
		run,
		"Item Sub Group",
		"item_sub_group",
		"parent_item_sub_group",
		"G2 Demo Sub Groups",
		["G2 Cakes", "G2 Snacks", "G2 Juices"],
	)
	run.cache.tables = []
	if not zones:
		return
	layout = [
		("G2-T01", 0, 4, "Square"),
		("G2-T02", 0, 4, "Square"),
		("G2-T03", 0, 2, "Circle"),
		("G2-T04", 1, 6, "Rectangle"),
		("G2-T05", 1, 8, "Rectangle"),
		("G2-T06", 2, 4, "Circle"),
		("G2-T07", 2, 2, "Square"),
		("G2-TA", 0, 0, "Square"),
	]
	for i, (name, z, seats, shape) in enumerate(layout):
		zone = zones[min(z, len(zones) - 1)]
		if not frappe.db.exists("Service Table", name):
			run.ensure(
				f"pos:table:{name}",
				lambda name=name, zone=zone, seats=seats, shape=shape, i=i: insert(
					{
						"doctype": "Service Table",
						"__newname": name,
						"name": name,
						"company": run.cache.company,
						"service_zone": zone,
						"no_of_seats": seats,
						"minimum_seating": 1 if seats else 0,
						"table_shape": shape,
						"layout_x": 40 + (i % 4) * 140,
						"layout_y": 40 + (i // 4) * 120,
						"layout_width": 100,
						"layout_height": 80,
						"is_take_away": int(name == "G2-TA"),
						"status": "Available",
					}
				),
			)
		if frappe.db.exists("Service Table", name):
			run.cache.tables.append(frappe._dict(name=name, zone=zone, seats=seats))


def setup_dining_masters(run):
	allergens = {"Gluten": "GL", "Dairy": "DA", "Nuts": "NU", "Egg": "EG"}
	for name, code in allergens.items():
		full = f"{name} (G2)"
		if not frappe.db.exists("POS Allergen", full):
			run.ensure(
				f"pos:allergen:{name}",
				lambda full=full, code=code: insert(
					{"doctype": "POS Allergen", "allergen_name": full, "short_code": code}
				),
			)
	tags = {
		"G2-RS-008": ["Gluten", "Dairy"],
		"G2-RS-007": ["Gluten", "Egg", "Dairy"],
		"G2-RS-006": ["Gluten", "Egg"],
		"G2-RS-013": ["Dairy", "Nuts"],
		"G2-RS-014": ["Dairy", "Nuts"],
		"G2-BK-002": ["Gluten", "Dairy", "Egg"],
	}
	if has_field("Item", "posa_allergens"):
		for code, names in tags.items():
			if not frappe.db.exists("Item", code):
				continue

			def tag(code=code, names=names):
				item = frappe.get_doc("Item", code)
				if item.get("posa_allergens"):
					return None
				for n in names:
					if frappe.db.exists("POS Allergen", f"{n} (G2)"):
						item.append("posa_allergens", {"allergen": f"{n} (G2)"})
				item.flags.ignore_permissions = True
				item.flags.ignore_item_price_sync = True
				item.save()
				return None

			run.ensure(f"pos:item-allergens:{code}", tag)

	courses = [
		("G2 Drinks", 0, 0, ["Restaurant Drinks"]),
		("G2 Starters", 1, 0, ["Restaurant Starters"]),
		("G2 Mains", 2, 0, ["Restaurant Mains", "Restaurant Bread"]),
		("G2 Desserts", 3, 1, ["Restaurant Desserts"]),
	]
	for name, seq, hold, groups in courses:
		if not frappe.db.exists("POS Course", name):
			run.ensure(
				f"pos:course:{name}",
				lambda name=name, seq=seq, hold=hold, groups=groups: insert(
					{
						"doctype": "POS Course",
						"course_name": name,
						"sequence": seq,
						"hold_until_fired": hold,
						"item_groups": [
							{"item_group": g} for g in groups if frappe.db.exists("Item Group", g)
						],
					}
				),
			)

	run.ensure(
		"pos:modifier:spice",
		lambda: insert(
			{
				"doctype": "POS Modifier Group",
				"group_name": "G2 Spice Level",
				"sequence": 1,
				"required": 1,
				"min_select": 1,
				"max_select": 1,
				"options": [
					{"option": "Mild"},
					{"option": "Medium", "is_default": 1},
					{"option": "Hot"},
				],
				"applies_to": [{"item_group": "Restaurant Mains"}],
			}
		),
	)
	run.ensure(
		"pos:modifier:burger",
		lambda: insert(
			{
				"doctype": "POS Modifier Group",
				"group_name": "G2 Burger Add-ons",
				"sequence": 2,
				"min_select": 0,
				"max_select": 3,
				"options": [{"option": "Extra Cheese"}, {"option": "Jalapenos"}, {"option": "No Onion"}],
				"applies_to": [{"item_code": "G2-RS-006"}],
			}
		),
	)

	try:
		from posawesome.posawesome.api.supermarket import ensure_void_reasons

		ensure_void_reasons()  # POS Awesome's own defaults; they stay after uninstall
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
	for reason, kind in (
		("Staff Meal (G2)", "Comp"),
		("Guest Complaint (G2)", "Comp"),
		("Wrong Order (G2)", "Both"),
	):
		if not frappe.db.exists("POS Void Reason", reason):
			run.ensure(
				f"pos:void-reason:{reason}",
				lambda reason=reason, kind=kind: insert(
					{"doctype": "POS Void Reason", "reason": reason, "reason_type": kind}
				),
			)
	frappe.db.commit()


def setup_misc_masters(run):
	manager = run.cache.users["manager"]
	if manager != "Administrator" and not frappe.db.exists("POS Manager PIN", manager):
		run.ensure(
			"pos:manager-pin",
			lambda: insert(
				{
					"doctype": "POS Manager PIN",
					"user": manager,
					"pin": data.MANAGER_PIN,
					"card_no": "G2MGRCARD01",
				}
			),
		)
	for rfid in ("G2RFID0001", "G2RFID0002", "G2RFID0003"):
		if not frappe.db.exists("RFID Card", rfid):
			run.ensure(
				f"pos:rfid:{rfid}", lambda rfid=rfid: insert({"doctype": "RFID Card", "rfid_number": rfid})
			)
	if not frappe.db.exists("POS Kiosk Device", "G2-KIOSK-01"):
		run.ensure(
			"pos:kiosk-device",
			lambda: insert(
				{
					"doctype": "POS Kiosk Device",
					"device_id": "G2-KIOSK-01",
					"device_name": "G2 Price Checker by Entrance",
				}
			),
		)
	try:
		from posawesome.posawesome.api.shelf_labels import ensure_templates

		ensure_templates()
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
	if not frappe.db.exists("POS Shelf Label Template", "G2 Demo 50x30"):
		run.ensure(
			"pos:label-template",
			lambda: insert(
				{
					"doctype": "POS Shelf Label Template",
					"template_name": "G2 Demo 50x30",
					"output": "HTML",
					"label_kind": "Standard",
					"width_mm": 50,
					"height_mm": 30,
					"columns": 1,
					"page_size": "Label",
					"body": (
						'<div class="lbl"><div class="nm">{{ item_name }}</div>'
						'<div class="pr">{{ price }}</div><div class="bc">{{ barcode_svg }}</div></div>'
					),
					"css": ".lbl{font-family:Arial;padding:2mm}.nm{font-size:9pt}.pr{font-size:16pt;font-weight:bold}",
				}
			),
		)
	for t in ("G2 Damaged Return", "G2 Shop Transfer"):
		if not frappe.db.exists("Gate Pass Type", t):
			run.ensure(
				f"pos:gate-pass-type:{t}",
				lambda t=t: insert({"doctype": "Gate Pass Type", "shop_return_type": t}),
			)
	for t in ("G2 Wedding", "G2 Corporate Lunch", "G2 Birthday"):
		if not frappe.db.exists("Event Type", t):
			run.ensure(f"pos:event-type:{t}", lambda t=t: insert({"doctype": "Event Type", "event_type": t}))

	# POS expense heads
	run.cache.expense_heads = []
	for head in ("G2 Staff Tea", "G2 Cleaning Supplies", "G2 Electricity Bill"):
		if not frappe.db.exists("POS Expense Head", head):
			run.ensure(
				f"pos:expense-head:{head}",
				lambda head=head: insert(
					{
						"doctype": "POS Expense Head",
						"expense": head,
						"pos_expense_head_default": [
							{
								"company": run.cache.company,
								"expense_account": run.cache.accounts.utility
								if "Electric" in head
								else run.cache.accounts.shop_expenses,
								"cost_center": run.cache.cost_center,
							}
						],
					}
				),
			)
		if frappe.db.exists("POS Expense Head", head):
			run.cache.expense_heads.append(head)


# ---------------------------------------------------------------------- profiles
def _payments(run, keys):
	rows = []
	for i, key in enumerate(keys):
		mop = run.cache.mop.get(key)
		if mop:
			rows.append(
				{
					"mode_of_payment": mop,
					"default": int(i == 0),
					"allow_in_returns": int(key in ("cash", "card")),
				}
			)
	return rows


def _users(run, *keys):
	"""ERPNext wants exactly one default POS Profile per user and company."""
	seen, rows = set(), []
	for key in ("admin", *keys):
		user = "Administrator" if key == "admin" else run.cache.users.get(key)
		if user and user not in seen:
			seen.add(user)
			has_default = frappe.db.sql(
				"""select pf.name from `tabPOS Profile User` pfu join `tabPOS Profile` pf on pf.name = pfu.parent
				where pfu.user = %s and pf.company = %s and pfu.default = 1 and pf.disabled = 0 limit 1""",
				(user, run.cache.company),
			)
			rows.append({"user": user, "default": 0 if has_default else 1})
	return rows


def _theme():
	for t in ("Teal Elegance", "Emerald Green", "Default"):
		if frappe.db.exists("POS Theme", t):
			return t
	return frappe.db.get_value("POS Theme", {}, "name")


def profile_common(run, name, warehouse_key, payments, users):
	theme = _theme()
	values = {
		"doctype": "POS Profile",
		"__newname": name,
		"name": name,
		"company": run.cache.company,
		"customer": data.WALK_IN if frappe.db.exists("Customer", data.WALK_IN) else None,
		"country": data.COUNTRY,
		"warehouse": run.cache.warehouses[warehouse_key],
		"currency": run.cache.currency,
		"selling_price_list": run.cache.price_lists["selling"],
		"write_off_account": run.cache.write_off,
		"write_off_cost_center": run.cache.cost_center,
		"write_off_limit": 10,
		"account_for_change_amount": run.cache.cash_account,
		"cost_center": run.cache.cost_center,
		"update_stock": 1,
		"ignore_pricing_rule": 1,
		"allow_rate_change": 1,
		"allow_discount_change": 1,
		"applicable_for_users": users,
		"payments": payments,
		"custom_denominations": [{"mode_of_denomination": d} for d in run.cache.denominations],
		# POS Awesome general
		"posa_cash_mode_of_payment": run.cache.mop.cash,
		"posa_allow_return": 1,
		"posa_allow_user_to_edit_item_discount": 1,
		"posa_allow_user_to_edit_additional_discount": 1,
		"posa_max_discount_allowed": 20,
		"posa_display_items_in_stock": 1,
		"posa_display_item_code": 1,
		"posa_show_customer_balance": 1,
		"posa_allow_change_posting_date": 1,
		"posa_fetch_coupon": 1,
		"posa_allow_print_last_invoice": 1,
		"posa_allow_print_draft_invoices": 1,
		"posa_use_pos_awesome_payments": 1,
		"posa_allow_make_new_payments": 1,
		"posa_allow_reconcile_payments": 1,
		"posa_mrp_price_list": run.cache.price_lists["mrp"],
		"posa_allow_display_mrp": 1,
		"posa_enable_offline": 1,
		"posa_enable_offline_invoices": 1,
		"posa_offline_allow_new_customer": 1,
		"posa_enable_themes": 1 if theme else 0,
		"posa_default_theme": theme,
		"posa_allowed_themes": [
			{"theme": t}
			for t in ("Teal Elegance", "Midnight Dark", "Ocean Blue")
			if frappe.db.exists("POS Theme", t)
		],
		"posa_exchange_approver_role": "Sales Manager",
		"posa_fd_approver_role": "Sales Manager",
		"posa_fd_prebill_format": "Guest Check" if frappe.db.exists("Print Format", "Guest Check") else "",
		"posa_sm_label_template": "Shelf 58x38"
		if frappe.db.exists("POS Shelf Label Template", "Shelf 58x38")
		else "",
	}
	return values


def setup_retail_profile(run):
	if frappe.db.exists("POS Profile", RETAIL):
		run.cache.retail = RETAIL
		return
	values = profile_common(
		run,
		RETAIL,
		"retail",
		_payments(run, ["cash", "card", "jazzcash", "easypaisa", "gift"]),
		_users(run, "cashier", "manager"),
	)
	manager = run.cache.users["manager"]
	values.update(
		{
			"posa_allow_credit_sale": 1,
			"posa_allow_partial_payment": 1,
			"posa_auto_set_batch": 1,
			"posa_search_batch_no": 1,
			"posa_allow_sales_order": 1,
			"posa_use_delivery_charges": 1,
			"posa_allow_write_off_change": 1,
			"posa_scale_barcode_start": "21",
			"posa_scale_item_start": 1,
			"posa_scale_item_length": 7,
			"posa_scale_value_start": 8,
			"posa_scale_value_length": 5,
			"posa_scale_value_decimals": 3,
			"posa_scale_value_type": "Weight",
			"posa_enable_item_exchange": 1,
			"posa_enable_item_replacement": 1,
			"posa_allow_exchange_additional_payment": 1,
			"posa_allow_exchange_refund": 1,
			"posa_exchange_require_approval": 0,
			# supermarket
			"posa_enable_supermarket": 1,
			"posa_sm_manager_approval": 1,
			"posa_sm_approval_offline": "Not Allowed",
			"posa_sm_discount_limit": 10,
			"posa_sm_appr_price": 1,
			"posa_sm_appr_line_void": 1,
			"posa_sm_appr_cart_void": 1,
			"posa_sm_appr_no_sale": 1,
			"posa_sm_appr_reprint": 0,
			"posa_sm_appr_cash_out": 1,
			"posa_sm_managers": [{"user": manager}] if manager != "Administrator" else [],
			"posa_sm_void_reason": 1,
			"posa_sm_cash_drawer": 1,
			"posa_sm_drawer_on_cash": 1,
			"posa_sm_cash_pickup": 1,
			"posa_sm_drawer_limit": 50000,
			"posa_sm_safe_account": run.cache.accounts.safe,
			"posa_sm_cash_in_out_account": run.cache.accounts.over_short,
			"posa_sm_xz_report": 1,
			"posa_sm_quick_keys": 1,
			"posa_sm_ask_weight": 1,
			"posa_sm_weighed_uoms": "Kg",
			"posa_sm_hotkeys": 1,
			"posa_sm_hotkey_list": [
				{"key": "F2", "action": "Pay"},
				{"key": "F4", "action": "Hold"},
				{"key": "F6", "action": "Quick Keys"},
				{"key": "F8", "action": "No Sale"},
				{"key": "Ctrl+R", "action": "Returns"},
			],
			"posa_sm_mix_match": 1,
			"posa_sm_multibuy": 1,
			"posa_sm_offer_schedule": 1,
			"posa_sm_markdown_labels": 1,
			"posa_sm_savings_receipt": 1,
			"posa_sm_gift_cards": 1,
			"posa_sm_gift_card_item": "G2-SV-002" if frappe.db.exists("Item", "G2-SV-002") else None,
			"posa_sm_gift_card_mop": run.cache.mop.gift,
			"posa_sm_gift_card_expiry_days": 365,
			"posa_sm_store_credit": 1,
			"posa_sm_wallet_qr": 1 if run.cache.mop.jazzcash else 0,
			"posa_sm_wallet_list": [
				{
					"mode_of_payment": run.cache.mop.jazzcash,
					"title": "JazzCash QR",
					"payload": "00020101021126300012PK.G2DEMO0110G2DEMO00015303586"
					"5802PK5910G2 DEMO FD6006LAHORE6304",
					"reference_required": 1,
				}
			]
			if run.cache.mop.jazzcash
			else [],
			"posa_sm_shelf_labels": 1,
			"posa_sm_label_on_price": 1,
			"posa_sm_label_on_offer": 1,
			"posa_sm_stock_count": 1,
			"posa_sm_low_stock": 1,
			"posa_sm_till_monitor": 1,
			"posa_sm_dashboard": 1,
			"posa_sm_loss_reports": 1,
			"posa_sm_offer_reports": 1,
			"posa_sm_movers": 1,
			"posa_sm_e_receipt": 0,
		}
	)
	run.cache.retail = run.ensure("pos:profile:retail", lambda: insert(only_known("POS Profile", values)))


def setup_restaurant_profile(run):
	if frappe.db.exists("POS Profile", RESTAURANT):
		run.cache.restaurant = RESTAURANT
		return
	values = profile_common(
		run,
		RESTAURANT,
		"kitchen",
		_payments(run, ["cash", "card", "jazzcash"]),
		_users(run, "cashier", "manager", "waiter"),
	)
	zones = run.cache.zones or []
	values.update(
		{
			"taxes_and_charges": run.cache.tax_template,
			"posa_tax_inclusive": 1,
			"allow_service_zone": 1 if zones else 0,
			"default_service_zone": zones[0] if zones else None,
			"pos_service_zone": [{"service_zone": z, "allow_queue_ticket": 1} for z in zones],
			"posa_allow_order_type": 1,
			"pos_order_type": [{"order_type": o, "allow_queue_ticket": 1} for o in run.cache.order_types],
			"custom_allow_kot": 1,
			"posa_kot_on_each_save": 1,
			"applicable_for_captain": [{"user": run.cache.users["waiter"], "default": 1}],
			"posa_allow_zero_rate_for_buffet_production": 1,
			"posa_enable_fine_dining": 1,
			"posa_fd_covers": 1,
			"posa_fd_covers_required": 0,
			"posa_fd_seats": 1,
			"posa_fd_modifiers": 1,
			"posa_fd_courses": 1,
			"posa_fd_void_control": 1,
			"posa_fd_void_approval": 0,
			"posa_fd_prebill": 1 if frappe.db.exists("Print Format", "Guest Check") else 0,
			"posa_fd_floor_plan": 1,
			"posa_fd_table_cleaning": 1,
			"posa_fd_split_bill": 1,
			"posa_fd_expo": 1,
			"posa_fd_kds_item_bump": 1,
			"posa_fd_prep_minutes": 15,
			"posa_fd_86": 1,
			"posa_fd_allergens": 1,
			"posa_fd_reservations": 1,
			"posa_fd_reservation_hold_minutes": 20,
			"posa_fd_guest_profiles": 1,
			"posa_fd_feedback": 1,
		}
	)
	run.cache.restaurant = run.ensure(
		"pos:profile:restaurant", lambda: insert(only_known("POS Profile", values))
	)


def setup_kitchen_units(run):
	profile = run.cache.restaurant
	if not profile:
		return
	units = [
		("G2 Karahi Station", "Item Group", ["Restaurant Mains", "Restaurant Starters"], []),
		("G2 Tandoor", "Item Code", [], ["G2-RS-008", "G2-RS-009"]),
		("G2 Drinks & Desserts Bar", "Item Group", ["Restaurant Drinks", "Restaurant Desserts"], []),
	]
	run.cache.kitchen_units = []
	for name, apply_on, groups, items in units:
		if not frappe.db.exists("Kitchen Production Unit", name):
			run.ensure(
				f"pos:kitchen-unit:{name}",
				lambda name=name, apply_on=apply_on, groups=groups, items=items: insert(
					{
						"doctype": "Kitchen Production Unit",
						"production_unit_name": name,
						"company": run.cache.company,
						"pos_profile": profile,
						"apply_on": apply_on,
						"item_groups": [{"item_group": g} for g in groups],
						"items": [
							{"item_code": c, "item_group": run.cache.items[c].group}
							for c in items
							if frappe.db.exists("Item", c)
						],
						"from_warehouse": run.cache.warehouses["kitchen"],
						"to_warehouse": run.cache.warehouses["kitchen"],
						"allow_quick_production": 0,
					}
				),
			)
		if frappe.db.exists("Kitchen Production Unit", name):
			run.cache.kitchen_units.append(name)


# ---------------------------------------------------------------------- promotions
def setup_loyalty(run):
	name = "G2 Demo Rewards"
	if frappe.db.exists("Loyalty Program", name):
		run.cache.loyalty = name
		return
	run.cache.loyalty = run.ensure(
		"pos:loyalty-program",
		lambda: insert(
			{
				"doctype": "Loyalty Program",
				"loyalty_program_name": name,
				"loyalty_program_type": "Single Tier Program",
				"from_date": start_date(run),
				"customer_group": frappe.db.get_value(
					"Customer Group", {"is_group": 1, "parent_customer_group": ["in", ["", None]]}, "name"
				),
				"customer_territory": frappe.db.get_value(
					"Territory", {"is_group": 1, "parent_territory": ["in", ["", None]]}, "name"
				),
				"auto_opt_in": 0,
				"collection_rules": [{"tier_name": "G2 Silver", "collection_factor": 100, "min_spent": 0}],
				"conversion_factor": 1,
				"expiry_duration": 365,
				"expense_account": run.cache.accounts.shop_expenses,
				"cost_center": run.cache.cost_center,
				"company": run.cache.company,
			}
		),
	)
	if run.cache.loyalty:
		for cust in run.cache.customers[1:4]:
			if frappe.db.exists("Customer", cust):
				frappe.db.set_value("Customer", cust, "loyalty_program", run.cache.loyalty)
		frappe.db.commit()


def setup_offers(run):
	company = run.cache.company
	valid_from = start_date(run)
	retail, restaurant = run.cache.retail, run.cache.restaurant
	offers = {
		"happy_hours": {
			"title": "Bakery Happy Hours 10% (G2 Demo)",
			"apply_on": "Item Group",
			"offer_item_groups": [{"item_group": "Bakery"}],
			"offer": "Item Price",
			"discount_type": "Discount Percentage",
			"discount_percentage": 10,
			"discount_category": "Happy Hours",
			"posa_sm_daily_from": "16:00:00",
			"posa_sm_daily_to": "19:00:00",
			"pos_profile": retail,
			"auto": 1,
			"description": "10% off bakery items between 4 and 7 pm.",
		},
		"cola_free": {
			"title": "Buy 2 Cola Get 1 Free (G2 Demo)",
			"apply_on": "Item Code",
			"offer_items": [{"item_code": "G2-BV-002"}],
			"offer": "Give Product",
			"min_qty": 2,
			"given_qty": 1,
			"apply_type": "Item Code",
			"apply_item_code": "G2-BV-002",
			"discount_type": "Discount Percentage",
			"discount_percentage": 100,
			"discount_category": "Quantity Base",
			"pos_profile": retail,
			"auto": 1,
			"description": "Buy two 1.5 L colas and get the third free.",
		},
		"dairy_brand": {
			"title": "Dairy Gold 5% Off (G2 Demo)",
			"apply_on": "Brand",
			"offer_brands": [{"brand": "Dairy Gold"}],
			"offer": "Item Price",
			"discount_type": "Discount Percentage",
			"discount_percentage": 5,
			"auto": 0,
			"description": "5% off all Dairy Gold products (cashier applies).",
		},
		"big_basket": {
			"title": "Big Basket 5% Over Rs 10000 (G2 Demo)",
			"apply_on": "Transaction",
			"offer": "Grand Total",
			"min_amt": 10000,
			"discount_type": "Discount Percentage",
			"discount_percentage": 5,
			"auto": 1,
			"description": "5% off the bill above Rs 10,000.",
		},
		"welcome_coupon": {
			"title": "Welcome Coupon 10% (G2 Demo)",
			"apply_on": "Transaction",
			"offer": "Grand Total",
			"discount_type": "Discount Percentage",
			"discount_percentage": 10,
			"coupon_based": 1,
			"auto": 0,
			"description": "10% off with coupon G2WELCOME.",
		},
		"referral": {
			"title": "Referral Reward Rs 300 (G2 Demo)",
			"apply_on": "Transaction",
			"offer": "Grand Total",
			"discount_type": "Discount Amount",
			"discount_amount": 300,
			"coupon_based": 1,
			"auto": 0,
			"description": "Rs 300 off for referred customers.",
		},
		"restaurant_drinks": {
			"title": "Free Chai With Karahi (G2 Demo)",
			"apply_on": "Item Group",
			"offer_item_groups": [{"item_group": "Restaurant Mains"}],
			"offer": "Give Product",
			"min_qty": 1,
			"given_qty": 1,
			"apply_type": "Item Code",
			"apply_item_code": "G2-RS-011",
			"discount_type": "Discount Percentage",
			"discount_percentage": 100,
			"pos_profile": restaurant,
			"auto": 0,
			"description": "One free chai with every main course.",
		},
	}
	if run.cache.loyalty:
		offers["loyalty"] = {
			"title": "Loyalty Bonus 50 Points (G2 Demo)",
			"apply_on": "Transaction",
			"offer": "Loyalty Point",
			"min_amt": 5000,
			"loyalty_program": run.cache.loyalty,
			"loyalty_points": 50,
			"auto": 1,
			"description": "50 bonus loyalty points on bills above Rs 5,000.",
		}
	run.cache.offers = {}
	for key, values in offers.items():
		title = values["title"]
		if frappe.db.exists("POS Offer", title):
			run.cache.offers[key] = title
			continue
		doc = {
			"doctype": "POS Offer",
			"company": company,
			"valid_from": valid_from,
			"valid_upto": add_days(nowdate(), 60),
			**values,
		}
		name = run.ensure(f"pos:offer:{key}", lambda doc=doc: insert(only_known("POS Offer", doc)))
		if name:
			run.cache.offers[key] = name


def setup_coupons_and_referrals(run):
	offers = run.cache.offers
	company = run.cache.company
	run.cache.coupons = {}
	if offers.get("welcome_coupon"):
		run.cache.coupons["welcome"] = run.ensure(
			"pos:coupon:welcome",
			lambda: insert(
				{
					"doctype": "POS Coupon",
					"coupon_name": "G2 Welcome Coupon",
					"coupon_type": "Promotional",
					"coupon_code": "G2WELCOME",
					"pos_offer": offers["welcome_coupon"],
					"valid_from": start_date(run),
					"valid_upto": add_days(nowdate(), 60),
					"maximum_use": 100,
					"company": company,
					"description": "Demo promotional coupon",
				}
			),
		)
		gift_customer = run.cache.customers[1]
		run.cache.coupons["gift"] = run.ensure(
			"pos:coupon:gift",
			lambda: (
				insert(
					{
						"doctype": "POS Coupon",
						"coupon_name": "G2 Gift Coupon Ahmed",
						"coupon_type": "Gift Card",
						"customer": gift_customer,
						"pos_offer": offers["welcome_coupon"],
						"valid_from": start_date(run),
						"valid_upto": add_days(nowdate(), 30),
						"company": company,
					}
				)
				if frappe.db.exists("Customer", gift_customer)
				else None
			),
		)
	if offers.get("referral"):
		cust = run.cache.customers[2]
		run.ensure(
			"pos:referral-code",
			lambda: (
				insert(
					{
						"doctype": "Referral Code",
						"referral_name": "G2-REF-FATIMA",
						"company": company,
						"customer": cust,
						"customer_offer": offers["referral"],
						"primary_offer": offers.get("welcome_coupon"),
						"mobile_no": "03000000003",
					}
				)
				if frappe.db.exists("Customer", cust)
				else None
			),
		)


def setup_delivery_charges(run):
	company = run.cache.company
	profiles = [p for p in (run.cache.retail, run.cache.restaurant) if p]
	run.cache.delivery_charges = run.ensure(
		"pos:delivery:gulberg",
		lambda: insert(
			{
				"doctype": "Delivery Charges",
				"label": "G2 Gulberg Delivery",
				"company": company,
				"default_rate": 150,
				"shipping_account": run.cache.accounts.delivery_income,
				"cost_center": run.cache.cost_center,
				"profiles": [
					{"pos_profile": p, "rate": 150 if p == run.cache.retail else 200} for p in profiles
				],
			}
		),
	)
	run.ensure(
		"pos:delivery:dha",
		lambda: insert(
			{
				"doctype": "Delivery Charges",
				"label": "G2 DHA Delivery",
				"company": company,
				"default_rate": 250,
				"shipping_account": run.cache.accounts.delivery_income,
				"cost_center": run.cache.cost_center,
			}
		),
	)
	if run.cache.delivery_charges and has_field("Address", "posa_delivery_charges"):
		cust = run.cache.customers[1]
		address = frappe.db.get_value(
			"Dynamic Link", {"link_doctype": "Customer", "link_name": cust, "parenttype": "Address"}, "parent"
		)
		if address:
			frappe.db.set_value("Address", address, "posa_delivery_charges", run.cache.delivery_charges)
			frappe.db.commit()


def setup_supermarket_masters(run):
	retail = run.cache.retail
	company = run.cache.company
	if not retail:
		return
	deals = [
		(
			"juices",
			"Any 3 Juices for Rs 1000 (G2)",
			"Mix and Match",
			3,
			1000,
			["G2-BV-003", "G2-BV-004", "G2-BV-005"],
			[],
			[],
			None,
		),
		("yogurt", "2 Yogurt for Rs 520 (G2)", "Multi-Buy", 2, 520, ["G2-DY-002"], [], [], None),
		(
			"biscuits",
			"Weekend Crisp Valley 3 for Rs 800 (G2)",
			"Mix and Match",
			3,
			800,
			[],
			[],
			["Crisp Valley"],
			"Sat,Sun",
		),
	]
	for key, title, kind, qty, price, items, groups, brands, days in deals:
		run.ensure(
			f"pos:deal:{key}",
			lambda title=title, kind=kind, qty=qty, price=price, items=items, groups=groups, brands=brands, days=days: (
				insert(
					{
						"doctype": "POS Deal",
						"title": title,
						"deal_type": kind,
						"quantity": qty,
						"deal_price": price,
						"repeat": 1,
						"priority": 1,
						"company": company,
						"valid_from": start_date(run),
						"valid_upto": add_days(nowdate(), 30),
						"days": days,
						"items": [{"item_code": c} for c in items if frappe.db.exists("Item", c)],
						"item_groups": [{"item_group": g} for g in groups],
						"brands": [{"brand": b} for b in brands],
						"pos_profiles": [{"pos_profile": retail}],
						"description": "Demo deal",
					}
				)
			),
		)

	pages = [
		(
			"produce",
			"G2 Fresh Produce",
			1,
			"#2e7d32",
			["G2-FP-001", "G2-FP-002", "G2-FP-003", "G2-FP-004", "G2-SW-001", "G2-SW-002"],
		),
		(
			"bakery",
			"G2 Bakery Favourites",
			2,
			"#8d6e63",
			["G2-BK-001", "G2-BK-004", "G2-BK-005", "G2-BK-007"],
		),
	]
	for key, page, seq, color, codes in pages:
		if frappe.db.exists("POS Quick Key Page", page):
			continue
		run.ensure(
			f"pos:quick-keys:{key}",
			lambda page=page, seq=seq, color=color, codes=codes: insert(
				{
					"doctype": "POS Quick Key Page",
					"page_name": page,
					"sequence": seq,
					"color": color,
					"pos_profiles": [{"pos_profile": retail}],
					"keys": [
						{
							"item_code": c,
							"label": run.cache.items[c].name[:18],
							"ask_weight": int(c in data.WEIGHED),
						}
						for c in codes
						if frappe.db.exists("Item", c)
					],
				}
			),
		)

	if not frappe.db.exists("POS Kiosk Display", "G2 Demo Price Checker"):
		run.ensure(
			"pos:kiosk-display",
			lambda: insert(
				only_known(
					"POS Kiosk Display",
					{
						"doctype": "POS Kiosk Display",
						"display_name": "G2 Demo Price Checker",
						"enabled": 1,
						"company": company,
						"apply_to_all_profiles": 0,
						"pos_profiles": [{"pos_profile": retail}],
						"tagline": "Scan & check the price",
						"show_right_sidebar": 1,
						"right_sidebar_content": "Offers",
						"slides": [
							{
								"zone": "Centre",
								"slide_type": "Text",
								"title": "Fresh from our bakery",
								"subtitle": "Baked every morning",
							},
							{
								"zone": "Centre",
								"slide_type": "Item",
								"item_code": "G2-BK-002",
								"title": "Chocolate Fudge Cake",
							},
						]
						+ (
							[
								{
									"zone": "Right Sidebar",
									"slide_type": "POS Offer",
									"pos_offer": run.cache.offers["cola_free"],
								}
							]
							if run.cache.offers.get("cola_free")
							else []
						),
						"ticker_items": [
							{"text": "Buy 2 colas, get 1 free"},
							{"text": "Any 3 juices for Rs 1000"},
							{"text": "Bakery happy hours 4 to 7 pm: 10% off"},
						],
					},
				)
			),
		)


def run_all(run):
	run.log("POS Awesome masters: denominations, layout, dining, profiles, offers, deals...")
	setup_denominations(run)
	setup_order_types(run)
	setup_restaurant_layout(run)
	setup_dining_masters(run)
	setup_misc_masters(run)
	setup_retail_profile(run)
	setup_restaurant_profile(run)
	setup_kitchen_units(run)
	setup_loyalty(run)
	setup_offers(run)
	setup_coupons_and_referrals(run)
	setup_delivery_charges(run)
	setup_supermarket_masters(run)
	frappe.clear_cache(doctype="POS Profile")
