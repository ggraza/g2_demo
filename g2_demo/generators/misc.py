"""The rest of POS Awesome's doctypes: supermarket extras, catering, gate passes,
utilities, HR, labels and cash counter closing."""

import frappe
from frappe.utils import add_days, flt, get_first_day, getdate, now_datetime, nowdate

from g2_demo.config import data
from g2_demo.generators.utils import at, clip, demo_dates, insert, start_date


def supermarket_extras(run):
	company = run.cache.company
	pl = run.cache.price_lists["selling"]
	retail = run.cache.retail

	run.ensure(
		"misc:markdown:bread",
		lambda: (
			insert(
				{
					"doctype": "POS Markdown",
					"item_code": "G2-BK-004",
					"reason": "Near Expiry",
					"company": company,
					"price_list": pl,
					"markdown_price": 150,
					"qty": 5,
					"valid_upto": nowdate(),
					"expiry_date": add_days(nowdate(), 1),
				},
				submit=True,
			)
			if frappe.db.exists("Item", "G2-BK-004")
			else None
		),
	)
	batch = frappe.db.get_value("Batch", {"item": "G2-DY-002"}, "name", order_by="creation desc")
	if batch:
		run.ensure(
			"misc:markdown:yogurt",
			lambda: insert(
				{
					"doctype": "POS Markdown",
					"item_code": "G2-DY-002",
					"batch_no": batch,
					"reason": "Near Expiry",
					"company": company,
					"price_list": pl,
					"markdown_price": 199,
					"qty": 3,
					"valid_upto": add_days(nowdate(), 1),
					"expiry_date": frappe.db.get_value("Batch", batch, "expiry_date"),
				},
				submit=True,
			),
		)
	run.ensure(
		"misc:markdown:cake-damaged",
		lambda: (
			insert(
				{
					"doctype": "POS Markdown",
					"item_code": "G2-BK-003",
					"reason": "Damaged Pack",
					"company": company,
					"price_list": pl,
					"markdown_price": 1400,
					"qty": 1,
					"valid_upto": add_days(nowdate(), 2),
				}
			)
			if frappe.db.exists("Item", "G2-BK-003")
			else None
		),
	)

	from posawesome.posawesome.api import supermarket as sm

	cust = run.cache.customers[1] if len(run.cache.customers) > 1 else None
	for key, card_no, kind, amount, store_credit in (
		("gift-1", "G2GC0001", "Sold", 5000, False),
		("gift-2", "G2GC0002", "Sold", 2500, False),
		("store-credit", "G2SC0001", "Store Credit", 750, True),
	):
		run.ensure(
			f"misc:{key}",
			lambda card_no=card_no, kind=kind, amount=amount, store_credit=store_credit: sm._add_entry(
				card_no,
				kind,
				amount,
				"G2 demo issue",
				company,
				customer=cust,
				expiry_days=365,
				store_credit=store_credit,
			),
		)

	if frappe.db.exists("POS Gift Card", "G2GC0001") and not run.get("misc:gift-1-topup"):
		try:
			sm._add_entry("G2GC0001", "Top Up", 1000, "G2 demo top-up", company)
			frappe.db.commit()
			run.track("misc:gift-1-topup", ("POS Gift Card", "G2GC0001"))
		except Exception:
			frappe.db.rollback()
	if frappe.db.exists("POS Gift Card", "G2GC0002"):
		frappe.db.set_value(
			"POS Gift Card", "G2GC0002", "status", "Blocked"
		)  # a blocked card to test refusals
		frappe.db.commit()

	template = "G2 Demo 50x30" if frappe.db.exists("POS Shelf Label Template", "G2 Demo 50x30") else None
	for i, (code, reason) in enumerate(
		(
			("G2-BV-002", "Offer Start"),
			("G2-GR-002", "Price Change"),
			("G2-BK-002", "New Price"),
			("G2-DY-001", "Manual"),
		)
	):
		it = run.cache.items.get(code)
		if not it or not frappe.db.exists("Item", code):
			continue
		run.ensure(
			f"misc:shelf-label:{code}",
			lambda it=it, reason=reason, i=i: insert(
				{
					"doctype": "POS Shelf Label Queue",
					"item_code": it.code,
					"uom": it.uom,
					"price_list": pl,
					"reason": reason,
					"new_price": it.rate,
					"offer_text": "Buy 2 get 1 free" if reason == "Offer Start" else None,
					"valid_until": add_days(nowdate(), 14) if reason == "Offer Start" else None,
					"template": template,
					"copies": 2,
					"status": ("Pending", "Pending", "Printed", "Skipped")[i],
					"company": company,
				}
			),
		)

	if retail:
		run.ensure(
			"misc:till",
			lambda: insert(
				{
					"doctype": "POS Till Status",
					"till_name": "G2 Retail Till 1",
					"pos_profile": retail,
					"user": run.cache.users.get("cashier"),
					"company": company,
					"last_seen": now_datetime(),
					"last_sync": now_datetime(),
					"offline_pending": 0,
					"offline_failed": 0,
					"device_id": "G2-TILL-01",
					"app_version": "16.0.0",
					"ip": "192.0.2.10",
					"browser": "Chrome (demo)",
					"pos_opening_shift": frappe.db.get_value(
						"POS Opening Shift", {"pos_profile": retail, "status": "Open", "docstatus": 1}, "name"
					),
				}
			),
		)


def restaurant_extras(run):
	company = run.cache.company
	profile = run.cache.restaurant
	tables = [t for t in (run.cache.tables or []) if t.seats]
	if profile and tables:
		today = getdate(nowdate())
		bookings = [
			("res-1", "Kamran Akhtar", 4, add_days(today, 1), 20, "Booked", tables[0], "Birthday", 0),
			(
				"res-2",
				"Nadia Hussain",
				2,
				add_days(today, 1),
				21,
				"Confirmed",
				tables[min(1, len(tables) - 1)],
				"Anniversary",
				0,
			),
			(
				"res-3",
				"Saad Family",
				6,
				add_days(today, 2),
				19,
				"Booked",
				tables[min(3, len(tables) - 1)],
				"Celebration",
				0,
			),
			(
				"res-4",
				"Hamza Ali",
				3,
				add_days(today, -1),
				20,
				"Completed",
				tables[min(2, len(tables) - 1)],
				None,
				0,
			),
			(
				"res-5",
				"Maria Joseph",
				2,
				add_days(today, -1),
				21,
				"No Show",
				tables[min(4, len(tables) - 1)],
				"Date",
				0,
			),
			("res-6", "Walk-in Waitlist", 2, today, 20, "Booked", None, None, 1),
		]
		for key, guest, size, day, hour, status, table, occasion, waitlist in bookings:
			run.ensure(
				f"misc:reservation:{key}",
				lambda guest=guest, size=size, day=day, hour=hour, status=status, table=table, occasion=occasion, waitlist=waitlist: (
					insert(
						{
							"doctype": "POS Reservation",
							"guest_name": guest,
							"phone": "03001234567",
							"party_size": size,
							"is_waitlist": waitlist,
							"reservation_start": at(day, hour),
							"duration_minutes": 90,
							"quoted_wait_minutes": 25 if waitlist else None,
							"status": status,
							"company": company,
							"pos_profile": profile,
							"service_zone": table.zone if table else None,
							"service_table": table.name if table else None,
							"occasion": occasion,
							"allergies": "Nuts" if guest.startswith("Saad") else None,
							"notes": "Demo reservation",
							"deposit_amount": 2000 if size >= 6 else 0,
						}
					)
				),
			)

	items = [
		it
		for it in run.cache.items.values()
		if it.group.startswith("Restaurant") and frappe.db.exists("Item", it.code)
	]
	if items and not frappe.db.exists("Buffet Menu", "G2 Hi-Tea Buffet"):
		run.ensure(
			"misc:buffet-menu",
			lambda: insert(
				{
					"doctype": "Buffet Menu",
					"menu_name": "G2 Hi-Tea Buffet",
					"service_zone": (run.cache.zones or [None])[0],
					"active": 1,
					"buffet_item": "G2-SV-001" if frappe.db.exists("Item", "G2-SV-001") else None,
					"items": [
						{
							"item_code": it.code,
							"item_group": it.group,
							"item_name": it.name,
							"uom": it.uom,
							"display": 1,
							"available": 1,
						}
						for it in items[:10]
					],
					"remarks": "Weekend hi-tea, 4 to 7 pm",
				}
			),
		)


def catering_and_orders(run):
	company = run.cache.company
	customers = [c for c in run.cache.customers if frappe.db.exists("Customer", c)]
	corp = next(
		(c for c in customers if "Catering" in c or "Events" in c), customers[-1] if customers else None
	)
	if not corp:
		return
	day = demo_dates(run)[-1]
	menu = [("G2-RS-005", 0.5), ("G2-RS-003", 0.25), ("G2-RS-008", 2), ("G2-RS-013", 1), ("G2-RS-011", 1)]
	guests = 150
	rows = []
	for code, per_head in menu:
		it = run.cache.items.get(code)
		if not it or not frappe.db.exists("Item", code):
			continue
		qty = per_head * guests
		rows.append(
			{
				"item_code": code,
				"uom": it.uom,
				"stock_uom": it.uom,
				"conversion_factor": 1,
				"per_head_qty": per_head,
				"oh": qty,
				"rate": it.rate,
				"amount": flt(qty * it.rate),
			}
		)
	if rows:
		run.ensure(
			"misc:food-quantity-sheet",
			lambda: insert(
				{
					"doctype": "Food Quantity Sheet",
					"naming_series": "FQS.-.abbr.-.YYYY.-",
					"customer": corp,
					"posting_date": day,
					"posting_time": clip(day, "11:00:00"),
					"delivery_date": add_days(day, 5),
					"delivery_time": "19:00:00",
					"company": company,
					"number_of_guests": guests,
					"margin": 15,
					"event_type": "G2 Wedding" if frappe.db.exists("Event Type", "G2 Wedding") else None,
					"order_booker": "Demo Manager",
					"price_list": run.cache.price_lists["selling"],
					"items": rows,
					"grand_total": sum(r["amount"] for r in rows),
					"remarks": "Wedding dinner for 150 guests (demo)",
				},
				submit=True,
			),
		)

	shop_items = [
		run.cache.items[c]
		for c in ("G2-BK-001", "G2-BK-004", "G2-BK-006", "G2-SW-001")
		if c in run.cache.items
	]
	retail_cust = next((c for c in customers if "Mart" in c), corp)
	if shop_items:
		lines = [
			{
				"item_code": it.code,
				"qty": q,
				"rate": it.rate,
				"amount": flt(q * it.rate),
				"warehouse": run.cache.warehouses["bakery"],
			}
			for it, q in zip(shop_items, (50, 30, 20, 5), strict=False)
		]
		run.ensure(
			"misc:shop-order",
			lambda: insert(
				{
					"doctype": "Shop Order",
					"naming_series": "SHO.-.abbr.-.YYYY.-",
					"customer": retail_cust,
					"posting_date": day,
					"posting_time": clip(day, "09:30:00"),
					"delivery_date": add_days(day, 1),
					"company": company,
					"currency": run.cache.currency,
					"selling_price_list": run.cache.price_lists["selling"],
					"set_warehouse": run.cache.warehouses["bakery"],
					"items": lines,
					"grand_total": sum(r["amount"] for r in lines),
					"remarks": "Daily bakery supply to the shop (demo)",
				},
				submit=True,
			),
		)


def gate_passes(run):
	company = run.cache.company
	supplier = next((s for s in run.cache.suppliers if frappe.db.exists("Supplier", s)), None)
	customers = [c for c in run.cache.customers if frappe.db.exists("Customer", c)]
	cust = next((c for c in customers if "Mart" in c), None)
	day = demo_dates(run)[-1]

	def rows(codes, wh_key):
		out = []
		for code, qty in codes:
			it = run.cache.items.get(code)
			if it and frappe.db.exists("Item", code):
				out.append(
					{
						"item_code": code,
						"item_name": it.name,
						"qty": qty,
						"stock_uom": it.uom,
						"default_warehouse": run.cache.warehouses[wh_key],
					}
				)
		return out

	if supplier:
		po = frappe.db.get_value(
			"Purchase Order", {"supplier": supplier, "company": company, "docstatus": 1}, "name"
		)
		run.ensure(
			"misc:gate-pass:in",
			lambda: insert(
				{
					"doctype": "Gate Pass",
					"naming_series": "GP.YY.MM.DD.",
					"type": "IN",
					"party_type": "Supplier",
					"party": supplier,
					"party_name": supplier,
					"purchase_order": po,
					"driver_name": "Aslam (Demo)",
					"cnic": "35202-0000000-1",
					"drivers_phone_no": "03000001111",
					"company": company,
					"posting_date": str(day),
					"scaled": 1,
					"first_weight": 2450,
					"second_weight": 1980,
					"items": rows((("G2-BK-004", 40), ("G2-BK-005", 30)), "bakery"),
					"remarks": "Morning bakery delivery (demo)",
				},
				submit=True,
			),
		)
	if cust:
		run.ensure(
			"misc:gate-pass:out",
			lambda: insert(
				{
					"doctype": "Gate Pass",
					"naming_series": "GP.YY.MM.DD.",
					"type": "OUT",
					"party_type": "Customer",
					"party": cust,
					"party_name": cust,
					"driver_name": "Shahid (Demo)",
					"drivers_phone_no": "03000002222",
					"company": company,
					"posting_date": str(day),
					"items": rows((("G2-GR-001", 5), ("G2-GR-002", 12)), "main"),
					"remarks": "Wholesale dispatch (demo)",
				},
				submit=True,
			),
		)


def utilities_and_hr(run):
	company = run.cache.company
	customers = [c for c in run.cache.customers if frappe.db.exists("Customer", c)]
	cust = customers[2] if len(customers) > 2 else None
	if cust:
		meter = "G2-MTR-0001"
		if not frappe.db.exists("Electricity Meter Number", meter):
			run.ensure(
				"misc:meter",
				lambda: insert(
					{
						"doctype": "Electricity Meter Number",
						"company": company,
						"party_type": "Customer",
						"party": cust,
						"party_name": cust,
						"meter_no": meter,
						"reference_number": "LESCO-00000001",
						"customer_id": "CUST-001",
						"posting_date": start_date(run),
					}
				),
			)
		if frappe.db.exists("Electricity Meter Number", meter):
			for i, day in enumerate(demo_dates(run)[:2]):
				run.ensure(
					f"misc:meter-reading:{i}",
					lambda day=day, i=i: insert(
						{
							"doctype": "Electricity Meter Reading",
							"naming_series": "EMR.YY.MM.DD.",
							"posting_date": day,
							"party_type": "Customer",
							"party": cust,
							"party_name": cust,
							"company": company,
							"meter": meter,
							"reading": str(15230 + i * 42),
						},
						submit=True,
					),
				)
	run.ensure(
		"misc:ip-location",
		lambda: (
			insert(
				{
					"doctype": "IP Location",
					"company": company,
					"posting_date": start_date(run),
					"party_type": "Warehouse",
					"party": run.cache.warehouses["retail"],
					"ip_address": "192.0.2.10",
				}
			)
			if not frappe.db.exists("IP Location", "192.0.2.10")
			else None
		),
	)
	for emp in run.cache.employees or []:
		if frappe.db.exists("Employee Attendance", emp):
			continue
		run.ensure(
			f"misc:employee-attendance:{emp}",
			lambda emp=emp: insert(
				{
					"doctype": "Employee Attendance",
					"employee": emp,
					"month": get_first_day(nowdate()),
					"attendance": [
						{
							"shift_start": "09:00:00",
							"shift_end": "18:00:00",
							"shift_actual_start": f"09:0{i}:00",
							"shift_actual_end": f"18:1{i}:00",
						}
						for i in range(len(demo_dates(run)))
					],
				}
			),
		)
	run.ensure(
		"misc:commission-rule",
		lambda: insert(
			{
				"doctype": "Commission Rule",
				"title": "G2 Cake Commission",
				"apply_on": "Item Code",
				"items": [
					{"item_code": c, "item_name": run.cache.items[c].name, "uom": "Nos", "reduce_value": v}
					for c, v in (("G2-BK-002", 50), ("G2-BK-003", 40))
					if frappe.db.exists("Item", c)
				],
			}
		),
	)


def labels_and_formats(run):
	supplier = next((s for s in run.cache.suppliers if frappe.db.exists("Supplier", s)), None)
	rows = []
	for code in ("G2-BK-001", "G2-BK-004", "G2-SW-001", "G2-DY-001"):
		it = run.cache.items.get(code)
		if not it or not frappe.db.exists("Item", code):
			continue
		barcode = frappe.db.get_value("Item Barcode", {"parent": code}, "barcode")
		rows.append(
			{
				"barcode": barcode,
				"item_code": code,
				"item_name": it.name,
				"item_group": it.group,
				"print_qty": 10,
				"mrp": round(it.rate * 1.08),
				"sale_rate": str(it.rate),
				"weight": "1 kg" if it.uom == "Kg" else None,
				"sale_amount": it.rate,
			}
		)
	if rows:
		run.ensure(
			"misc:multi-barcode-labels",
			lambda: insert(
				{
					"doctype": "Multi Barcode Labels",
					"naming_series": "MBTL-.",
					"supplier": supplier,
					"barcode_style": "Barcode With Expiry & Price",
					"best_before": 1,
					"no_of_days": 3,
					"mfg_date": nowdate(),
					"bb_date": add_days(nowdate(), 3),
					"store_name": "G2 Demo Foods",
					"selling_price_list": run.cache.price_lists["selling"],
					"mrp_price_list": run.cache.price_lists["mrp"],
					"items": rows,
				}
			),
		)
	if not frappe.db.exists("RMS Print Format", "G2 Demo Receipt (RMS)"):
		run.ensure(
			"misc:rms-print-format",
			lambda: insert(
				{
					"doctype": "RMS Print Format",
					"__newname": "G2 Demo Receipt (RMS)",
					"name": "G2 Demo Receipt (RMS)",
					"doc_type": "Sales Invoice",
					"is_active": 0,
					"description": "Demo receipt layout for the RMS desktop printer bridge (inactive).",
					"csharp": "// demo layout: header, items, totals, footer\n",
				}
			),
		)


def cash_counter(run):
	"""Cash counter closing for the last closed retail shift."""
	retail = run.cache.retail
	closing = (
		frappe.db.get_value(
			"POS Closing Shift",
			{"pos_profile": retail, "docstatus": 1},
			["name", "posting_date"],
			as_dict=True,
			order_by="creation desc",
		)
		if retail
		else None
	)
	if not closing:
		return
	cash = frappe.db.get_value(
		"POS Closing Shift Detail",
		{"parent": closing.name, "mode_of_payment": run.cache.mop.cash},
		["closing_amount", "expected_amount"],
		as_dict=True,
	) or frappe._dict(closing_amount=0, expected_amount=0)
	supplier = next((s for s in run.cache.suppliers if frappe.db.exists("Supplier", s)), None)
	denoms = [d for d in ("5000", "1000", "500", "100") if d in run.cache.denominations]
	run.ensure(
		"misc:cash-counter-closing",
		lambda: insert(
			{
				"doctype": "Cash Counter Closing",
				"series": "ACC-CC-.YYYY.-",
				"user": run.cache.users.get("manager"),
				"company": run.cache.company,
				"currency": run.cache.currency,
				"posting_date": closing.posting_date,
				"opening_balance": 10000,
				"items": [
					{
						"payment_type": "Receive",
						"party_type": "Account",
						"party": run.cache.cash_account,
						"party_name": "Retail till",
						"linked_document": "POS Closing Shift",
						"document_no": closing.name,
						"amount": cash.closing_amount,
						"document_amount": cash.expected_amount,
						"difference_amount": flt(cash.closing_amount) - flt(cash.expected_amount),
						"mode_of_payment": run.cache.mop.cash,
						"narration": "Till cash handed to the counter",
					}
				]
				+ (
					[
						{
							"payment_type": "Pay",
							"party_type": "Supplier",
							"party": supplier,
							"party_name": supplier,
							"amount": 3500,
							"mode_of_payment": run.cache.mop.cash,
							"narration": "Paid vegetables supplier in cash",
						}
					]
					if supplier
					else []
				),
				"denominations": [
					{
						"mode_of_denomination": d,
						"opening_qty": 0,
						"closing_qty": q,
						"closing_cash": int(d) * q,
					}
					for d, q in zip(denoms, (2, 10, 8, 15), strict=False)
				],
				"note": "Demo cash counter closing",
			},
			submit=True,
		),
	)


def company_referral_settings(run):
	"""Referral fields on the demo's own company (not on a company the user keeps)."""
	if not run.params.get("own_company") or not run.cache.offers:
		return
	values = {}
	if frappe.get_meta("Company").has_field("posa_customer_offer") and run.cache.offers.get("referral"):
		values["posa_customer_offer"] = run.cache.offers["referral"]
	if frappe.get_meta("Company").has_field("posa_primary_offer") and run.cache.offers.get("welcome_coupon"):
		values["posa_primary_offer"] = run.cache.offers["welcome_coupon"]
	if values:
		frappe.db.set_value("Company", run.cache.company, values)
		frappe.db.commit()


def run_all(run):
	run.log(
		"Other POS Awesome documents: markdowns, gift cards, labels, reservations, catering, gate passes..."
	)
	for step in (
		supermarket_extras,
		restaurant_extras,
		catering_and_orders,
		gate_passes,
		utilities_and_hr,
		labels_and_formats,
		cash_counter,
		company_referral_settings,
	):
		try:
			step(run)
		except Exception as e:
			frappe.db.rollback()
			run.log(f"  ! {step.__name__}: {e}")
