"""ERPNext buying, stock and selling documents around the POS.

Stock arrives a few days before the first trading day, so every POS sale has stock:

    Material Request -> Purchase Order -> Purchase Receipt -> Purchase Invoice -> Payment Entry
    Stock Entry (Main Store -> Retail Store), Material Issue (spoilage), Stock Reconciliation
    Quotation -> Sales Order -> Delivery Note -> Sales Invoice -> Payment Entry (wholesale)
    Sales Order -> Sales Invoice (catering), Credit Note
"""

import frappe
from frappe.utils import add_days, flt, getdate

from g2_demo.generators.utils import clip, demo_dates, rng, save_submit, start_date

QTY = {"Nos": 240, "Kg": 120}
BIG_QTY = {"G2-BK-002": 40, "G2-BK-003": 40, "G2-GR-001": 120}


def _qty(it):
	return BIG_QTY.get(it.code, QTY.get(it.uom, 200))


def _set_date(doc, day, time="08:00:00"):
	doc.set_posting_time = 1
	doc.posting_date = getdate(day)
	doc.posting_time = clip(day, time)


def supplier_items(run, groups):
	return [
		it
		for it in run.cache.items.values()
		if it.stock and it.group in groups and frappe.db.exists("Item", it.code)
	]


def _po(run, supplier, items, day, warehouse_for):
	po = frappe.get_doc(
		{
			"doctype": "Purchase Order",
			"supplier": supplier,
			"company": run.cache.company,
			"transaction_date": day,
			"schedule_date": add_days(day, 1),
			"buying_price_list": run.cache.price_lists["buying"],
			"currency": run.cache.currency,
			"set_warehouse": None,
			"items": [
				{
					"item_code": it.code,
					"qty": _qty(it),
					"rate": it.buy,
					"uom": it.uom,
					"warehouse": warehouse_for(it),
					"schedule_date": add_days(day, 1),
				}
				for it in items
			],
		}
	)
	return save_submit(po)


def buying_cycle(run):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt
	from erpnext.stock.doctype.material_request.material_request import make_purchase_order
	from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice

	run.log("Buying: purchase orders, receipts, invoices and payments...")
	day0 = start_date(run)
	order_day = add_days(day0, -2)
	run.cache.purchase_invoices = []

	def warehouse_for(it):
		return run.cache.warehouses["main"] if it.group == "Grocery" else run.cache.warehouses[it.wh]

	for n, (supplier, groups) in enumerate(run.cache.suppliers.items()):
		if not frappe.db.exists("Supplier", supplier):
			continue
		items = supplier_items(run, groups)
		batched = [it for it in items if it.code in ("G2-DY-002",)]
		plain = [it for it in items if it not in batched]
		for part, part_items in (("main", plain), ("batch", batched)):
			if not part_items:
				continue
			key = f"buy:{n}:{part}"

			if n == 4 and part == "main":
				# grocery starts from a Material Request
				def make_mr(part_items=part_items):
					mr = frappe.get_doc(
						{
							"doctype": "Material Request",
							"material_request_type": "Purchase",
							"company": run.cache.company,
							"transaction_date": add_days(order_day, -1),
							"schedule_date": order_day,
							"items": [
								{
									"item_code": it.code,
									"qty": _qty(it),
									"uom": it.uom,
									"warehouse": warehouse_for(it),
									"schedule_date": order_day,
								}
								for it in part_items
							],
						}
					)
					return save_submit(mr)

				mr = run.ensure(f"{key}:material-request", make_mr)

				def po_from_mr(mr=mr, supplier=supplier):
					po = make_purchase_order(mr)
					po.supplier = supplier
					po.transaction_date = order_day
					po.buying_price_list = run.cache.price_lists["buying"]
					for row in po.items:
						row.schedule_date = add_days(order_day, 1)
						row.rate = run.cache.items[row.item_code].buy
					return save_submit(po)

				po = run.ensure(f"{key}:purchase-order", po_from_mr) if mr else None
			else:
				po = run.ensure(
					f"{key}:purchase-order",
					lambda supplier=supplier, part_items=part_items: _po(
						run, supplier, part_items, order_day, warehouse_for
					),
				)
			if not po:
				continue

			def receipt(po=po):
				pr = make_purchase_receipt(po)
				_set_date(pr, day0, "07:00:00")
				return save_submit(pr)

			pr = run.ensure(f"{key}:purchase-receipt", receipt)
			if not pr:
				continue

			def invoice(pr=pr, n=n, part=part):
				pi = make_purchase_invoice(pr)
				_set_date(pi, day0, "07:30:00")
				pi.bill_no = f"SUP-{n + 1:02d}-{part.upper()}"
				pi.bill_date = day0
				pi.due_date = add_days(day0, 30)
				return save_submit(pi)

			pi = run.ensure(f"{key}:purchase-invoice", invoice)
			if not pi:
				continue
			run.cache.purchase_invoices.append(pi)
			if n == 3:
				continue  # vegetables supplier stays unpaid (accounts payable test)

			def pay(pi=pi, n=n):
				pe = get_payment_entry("Purchase Invoice", pi, bank_account=run.cache.accounts.bank)
				pe.posting_date = add_days(day0, 1)
				pe.mode_of_payment = run.cache.mop.bank
				pe.reference_no = f"CHQ-{100200 + n}"
				pe.reference_date = add_days(day0, 1)
				if n == 2:  # partial payment
					pe.paid_amount = flt(pe.paid_amount / 2, 0)
					pe.received_amount = pe.paid_amount
					for ref in pe.references:
						ref.allocated_amount = pe.paid_amount
				return save_submit(pe)

			run.ensure(f"{key}:payment", pay)


def stock_moves(run):
	run.log("Stock: transfers, spoilage and a stock count...")
	day0 = start_date(run)
	company = run.cache.company
	grocery = [
		it for it in run.cache.items.values() if it.group == "Grocery" and frappe.db.exists("Item", it.code)
	]
	if grocery:

		def transfer():
			se = frappe.get_doc(
				{
					"doctype": "Stock Entry",
					"stock_entry_type": "Material Transfer",
					"purpose": "Material Transfer",
					"company": company,
					"from_warehouse": run.cache.warehouses["main"],
					"to_warehouse": run.cache.warehouses["retail"],
					"items": [
						{
							"item_code": it.code,
							"qty": int(_qty(it) * 0.7),
							"uom": it.uom,
							"conversion_factor": 1,
							"s_warehouse": run.cache.warehouses["main"],
							"t_warehouse": run.cache.warehouses["retail"],
						}
						for it in grocery
					],
				}
			)
			_set_date(se, day0, "10:00:00")
			return save_submit(se)

		run.ensure("stock:transfer", transfer)

	def spoilage():
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Issue",
				"purpose": "Material Issue",
				"company": company,
				"from_warehouse": run.cache.warehouses["bakery"],
				"remarks": "Expired bread and patties (demo)",
				"items": [
					{
						"item_code": "G2-BK-004",
						"qty": 3,
						"uom": "Nos",
						"conversion_factor": 1,
						"s_warehouse": run.cache.warehouses["bakery"],
					},
					{
						"item_code": "G2-BK-001",
						"qty": 5,
						"uom": "Nos",
						"conversion_factor": 1,
						"s_warehouse": run.cache.warehouses["bakery"],
					},
				],
			}
		)
		_set_date(se, add_days(day0, 1), "21:00:00")
		return save_submit(se)

	run.ensure("stock:spoilage", spoilage)

	def recount():
		sr = frappe.get_doc(
			{
				"doctype": "Stock Reconciliation",
				"company": company,
				"purpose": "Stock Reconciliation",
				"items": [
					{
						"item_code": "G2-BV-002",
						"warehouse": run.cache.warehouses["retail"],
						"qty": 236,
						"valuation_rate": 175,
					},
					{
						"item_code": "G2-BV-001",
						"warehouse": run.cache.warehouses["retail"],
						"qty": 238,
						"valuation_rate": 80,
					},
				],
			}
		)
		_set_date(sr, add_days(day0, 2), "22:00:00")
		return save_submit(sr)

	run.ensure("stock:reconciliation", recount)


def selling_cycle(run):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return
	from erpnext.selling.doctype.quotation.quotation import make_sales_order
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice as so_to_si
	from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice as dn_to_si

	run.log("Selling: quotations, orders, deliveries, invoices, payments and a credit note...")
	r = rng(run, "selling")
	days = demo_dates(run)
	company = run.cache.company
	main = run.cache.warehouses["main"]
	bakery = run.cache.warehouses["bakery"]
	customers = [c for c in run.cache.customers if "(Demo)" in c and frappe.db.exists("Customer", c)]
	corporate = [c for c in customers if any(w in c for w in ("Mart", "Catering", "Events"))] or customers
	grocery = [
		it for it in run.cache.items.values() if it.group == "Grocery" and frappe.db.exists("Item", it.code)
	]
	cakes = [
		run.cache.items[c] for c in ("G2-BK-002", "G2-BK-003", "G2-BK-008") if frappe.db.exists("Item", c)
	]

	def base(doctype, customer, day, items, warehouse, **extra):
		return {
			"doctype": doctype,
			"customer": customer,
			"company": company,
			"currency": run.cache.currency,
			"selling_price_list": run.cache.price_lists["selling"],
			**extra,
			"items": [
				{
					"item_code": it.code,
					"qty": q,
					"uom": it.uom,
					"warehouse": warehouse,
					"delivery_date": add_days(day, 1),
				}
				for it, q in items
			],
		}

	if not grocery or not corporate:
		return
	# Quotation -> Sales Order -> Delivery Note -> Sales Invoice -> Payment
	for n in range(min(2, len(days))):
		day = days[n]
		cust = corporate[n % len(corporate)]
		lines = [(it, r.choice((5, 10, 12))) for it in r.sample(grocery, min(4, len(grocery)))]
		key = f"sell:wholesale:{n}"

		def quotation(cust=cust, day=day, lines=lines):
			q = frappe.get_doc(
				{
					"doctype": "Quotation",
					"quotation_to": "Customer",
					"party_name": cust,
					"company": company,
					"currency": run.cache.currency,
					"selling_price_list": run.cache.price_lists["selling"],
					"transaction_date": day,
					"valid_till": add_days(day, 7),
					"items": [{"item_code": it.code, "qty": qty, "uom": it.uom} for it, qty in lines],
				}
			)
			return save_submit(q)

		qn = run.ensure(f"{key}:quotation", quotation)
		if not qn:
			continue

		def order(qn=qn, day=day):
			so = make_sales_order(qn)
			so.transaction_date = day
			so.delivery_date = add_days(day, 1)
			for row in so.items:
				row.delivery_date = add_days(day, 1)
				row.warehouse = main
			return save_submit(so)

		so = run.ensure(f"{key}:sales-order", order)
		if not so:
			continue

		def deliver(so=so, day=day):
			dn = make_delivery_note(so)
			_set_date(dn, add_days(day, 1) if getdate(add_days(day, 1)) <= days[-1] else day, "11:00:00")
			return save_submit(dn)

		dn = run.ensure(f"{key}:delivery-note", deliver)
		if not dn:
			continue

		def bill(dn=dn):
			si = dn_to_si(dn)
			_set_date(si, frappe.db.get_value("Delivery Note", dn, "posting_date"), "12:00:00")
			return save_submit(si)

		si = run.ensure(f"{key}:sales-invoice", bill)
		if si and n == 0:

			def receive(si=si):
				pe = get_payment_entry("Sales Invoice", si, bank_account=run.cache.accounts.bank)
				pe.posting_date = frappe.db.get_value("Sales Invoice", si, "posting_date")
				pe.mode_of_payment = run.cache.mop.bank
				pe.reference_no = "ONLINE-55001"
				pe.reference_date = pe.posting_date
				return save_submit(pe)

			run.ensure(f"{key}:payment", receive)

	# Catering: Sales Order -> Sales Invoice with stock, then a credit note
	if cakes:
		day = days[min(1, len(days) - 1)]
		cust = corporate[-1]
		lines = [(it, 6) for it in cakes]

		def catering_order():
			so = frappe.get_doc(
				{
					**base("Sales Order", cust, day, lines, bakery),
					"transaction_date": day,
					"delivery_date": add_days(day, 1),
					"po_no": "EVT-2026-07",
				}
			)
			return save_submit(so)

		so = run.ensure("sell:catering:sales-order", catering_order)
		if so:

			def catering_invoice():
				si = so_to_si(so)
				si.update_stock = 1
				for row in si.items:
					row.warehouse = bakery
				_set_date(si, day, "15:00:00")
				return save_submit(si)

			si = run.ensure("sell:catering:sales-invoice", catering_invoice)
			if si:

				def credit_note():
					ret = make_sales_return(si)
					ret.items = ret.items[:1]
					ret.items[0].qty = -1
					_set_date(ret, day, "18:00:00")
					return save_submit(ret)

				run.ensure("sell:catering:credit-note", credit_note)


def run_all(run):
	buying_cycle(run)
	stock_moves(run)
	selling_cycle(run)
