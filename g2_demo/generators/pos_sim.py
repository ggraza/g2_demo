"""POS trading days, made through POS Awesome's own server API.

For every day and POS Profile:

    POS Opening Shift (cash float with denominations)
    sales: update_invoice -> submit_invoice (the calls the POS screen makes); cash,
           card, wallets, split payments, change, coupons, delivery charges, a
           delivery order (Sales Order), a credit sale, batch and weighed items
    an offline sale uploaded through upload_offline_invoices
    a return against an earlier sale
    retail: manager approvals (right and wrong PIN), line / cart voids, no-sale,
            cash in / pickup / out, a POS expense invoice
    restaurant: dine-in on tables with covers, waiter, courses -> Kitchen Tickets
                and Queue Tickets; take-away; delivery
    POS Closing Shift (make_closing_shift_from_opening -> submit)

The last day (today) stays open, with a held draft, so the POS can be opened and
used straight away; an item replacement (POS Item Exchange) is made on it.
"""

import hashlib
import json
from contextlib import contextmanager

import frappe
from frappe.utils import add_days, cint, flt, getdate, nowdate

from g2_demo.config import data
from g2_demo.generators.utils import clip, clip_dt, demo_dates, insert, rng

SKIP_JOBS = {"posawesome.posawesome.api.kds.create_kitchen_tickets"}
INLINE_JOBS = {"frappe.model.delete_doc.delete_dynamic_links"}


@contextmanager
def controlled_jobs():
	"""Run POS Awesome's follow-up jobs inline or not at all.

	create_kitchen_tickets enqueues itself on the first save of a new invoice (the
	row is not in the database yet) and runs inline on the next save; the queued
	copy would make the tickets a second time, so it is dropped here.
	"""
	original = frappe.enqueue

	def enqueue(method, *args, **kwargs):
		name = method if isinstance(method, str) else f"{method.__module__}.{method.__qualname__}"
		if name in SKIP_JOBS:
			return None
		if name in INLINE_JOBS:
			kwargs["now"] = True
			kwargs.pop("enqueue_after_commit", None)
		return original(method, *args, **kwargs)

	frappe.enqueue = enqueue
	try:
		yield
	finally:
		frappe.enqueue = original


def sale_id(run, key):
	"""A stable sale id (posa_offline_id) per plan key, as the POS gives every cart."""
	digest = hashlib.sha1(f"{run.name}:{key}".encode()).hexdigest()[:10].upper()
	return f"G2D-{digest}"


# ---------------------------------------------------------------------- shifts
def open_shift(run, profile, day, key):
	cashier = run.cache.users.get("cashier") or "Administrator"
	denoms = [d for d in ("1000", "500", "100", "50", "10") if d in run.cache.denominations]
	qty = {"1000": 6, "500": 6, "100": 10, "50": 10, "10": 20}
	float_rows = [{"mode_of_denomination": d, "qty": qty[d], "amount": int(d) * qty[d]} for d in denoms]
	total = sum(r["amount"] for r in float_rows) or 10000
	modes = [r.mode_of_payment for r in frappe.get_cached_doc("POS Profile", profile).payments]

	def create():
		return insert(
			{
				"doctype": "POS Opening Shift",
				"period_start_date": clip_dt(day, 9),
				"posting_date": getdate(day),
				"set_posting_date": 1,
				"company": run.cache.company,
				"pos_profile": profile,
				"user": cashier,
				"balance_details": [
					{"mode_of_payment": m, "amount": total if m == run.cache.mop.cash else 0} for m in modes
				],
				"denomination_details": float_rows,
			},
			submit=True,
		)

	return run.ensure(f"{key}:opening", create)


def close_shift(run, shift, day, key, short=0):
	from posawesome.posawesome.doctype.pos_closing_shift.pos_closing_shift import (
		make_closing_shift_from_opening,
	)

	def create():
		opening = frappe.get_doc("POS Opening Shift", shift)
		closing = make_closing_shift_from_opening(json.dumps(opening.as_dict(), default=str))
		closing.period_end_date = clip_dt(day, 22)
		closing.posting_date = getdate(day)
		for row in closing.payment_reconciliation:
			row.closing_amount = flt(row.expected_amount) - (
				short if row.mode_of_payment == run.cache.mop.cash else 0
			)
		if not closing.get("denomination_details"):
			for d in opening.denomination_details:
				closing.append(
					"denomination_details",
					{
						"mode_of_denomination": d.mode_of_denomination,
						"opening_qty": d.qty,
						"opening_cash": d.amount,
						"closing_qty": d.qty,
						"closing_cash": d.amount,
					},
				)
		closing.flags.ignore_permissions = True
		closing.insert()
		closing.submit()
		return closing

	return run.ensure(f"{key}:closing", create)


# ---------------------------------------------------------------------- sales
def _lines(run, r, groups, n):
	pool = [it for it in run.cache.items.values() if it.group in groups and frappe.db.exists("Item", it.code)]
	pool = [it for it in pool if it.code not in ("G2-SV-002", "G2-SV-003")]
	picks = r.sample(pool, min(n, len(pool)))
	out = []
	for it in picks:
		if it.uom == "Kg":
			qty = r.choice((0.25, 0.5, 0.75, 1.0, 1.5))
		elif it.rate >= 1500:
			qty = 1
		else:
			qty = r.choice((1, 1, 2, 3))
		out.append((it, qty))
	return out


def invoice_payload(run, profile, shift, day, time, customer, lines, key, **extra):
	items = []
	for i, (it, qty) in enumerate(lines):
		row = {
			"item_code": it.code,
			"item_name": it.name,
			"qty": qty,
			"stock_qty": qty,
			"uom": it.uom,
			"stock_uom": it.uom,
			"conversion_factor": 1,
			"rate": it.rate,
			"price_list_rate": it.rate,
			"posa_row_id": f"{sale_id(run, key)}-{i}",
		}
		row.update(extra.pop(f"row{i}", {}) or {})
		items.append(row)
	doc = {
		"doctype": "Sales Invoice",
		"is_pos": 1,
		"ignore_pricing_rule": 1,
		"company": run.cache.company,
		"pos_profile": profile,
		"currency": run.cache.currency,
		"selling_price_list": run.cache.price_lists["selling"],
		"customer": customer,
		"posting_date": str(getdate(day)),
		"posting_time": clip(day, time),
		"set_posting_time": 1,
		"update_stock": 1,
		"posa_pos_opening_shift": shift,
		"posa_offline_id": sale_id(run, key),
		"items": items,
		"taxes": [],
	}
	doc.update(extra)
	return doc


def pay(doc_dict, plan, cash_mode):
	"""Fill the payment rows: plan is 'cash', 'cash_change', 'split', 'credit', or a mode name."""
	total = flt(doc_dict.get("rounded_total") or doc_dict.get("grand_total"))
	rows = doc_dict.get("payments") or []
	for row in rows:
		row["amount"] = 0
	if plan == "credit" or not rows:
		return doc_dict
	by_mode = {r["mode_of_payment"]: r for r in rows}
	if plan == "split" and len(rows) > 1:
		cash = by_mode.get(cash_mode) or rows[0]
		other = next(r for r in rows if r is not cash)
		cash["amount"] = flt(total * 0.4, 0)
		other["amount"] = total - cash["amount"]
	elif plan == "cash_change" and cash_mode in by_mode:
		by_mode[cash_mode]["amount"] = (int(total // 500) + 1) * 500
	elif plan in by_mode:
		by_mode[plan]["amount"] = total
	else:
		(by_mode.get(cash_mode) or rows[0])["amount"] = total
	return doc_dict


def pos_sale(run, key, payload, plan="cash", submit=True, data_extra=None):
	"""Save as the POS does (update_invoice), then pay and submit (submit_invoice)."""
	from posawesome.posawesome.api.posapp import submit_invoice, update_invoice

	def create():
		draft = update_invoice(json.dumps(payload, default=str))
		frappe.db.commit()
		if not submit:
			return draft
		inv = draft.as_dict(convert_dates_to_str=True)
		pay(inv, plan, run.cache.mop.cash)
		submit_data = {"due_date": str(add_days(payload["posting_date"], 14))} if plan == "credit" else {}
		submit_data.update(data_extra or {})
		try:
			result = submit_invoice(json.dumps(inv, default=str), json.dumps(submit_data))
		except Exception:
			# leave no orphan draft behind; the error is recorded by run.ensure
			frappe.db.rollback()
			if frappe.db.get_value("Sales Invoice", draft.name, "docstatus") == 0:
				frappe.delete_doc("Sales Invoice", draft.name, force=1, ignore_permissions=True)
				frappe.db.commit()
			raise
		return ("Sales Invoice", result["name"])

	return run.ensure(key, create)


def offline_sale(run, key, profile, shift, day, time, lines):
	from posawesome.posawesome.api.offline import upload_offline_invoices

	def create():
		payload = invoice_payload(run, profile, shift, day, time, data.WALK_IN, lines, key)
		total = sum(flt(it.rate) * flt(q) for it, q in lines)
		payload["grand_total"] = payload["rounded_total"] = total
		payload["payments"] = [{"mode_of_payment": run.cache.mop.cash, "amount": total, "default": 1}]
		res = upload_offline_invoices(
			json.dumps(
				[
					{
						"offline_id": payload["posa_offline_id"],
						"invoice": payload,
						"data": {},
						"created_on": f"{getdate(day)} {clip(day, time)}",
						"pos_profile": profile,
						"pos_opening_shift": shift,
						"grand_total": total,
					}
				],
				default=str,
			),
			process_now=1,
		)
		row = (res or [{}])[0]
		if row.get("status") not in ("Synced", "Duplicate"):
			frappe.throw(f"Offline upload {row.get('status')}: {row.get('error')}")
		run.track(f"{key}:queue", ("POS Offline Invoice", payload["posa_offline_id"]))
		return ("Sales Invoice", row.get("sales_invoice"))

	return run.ensure(key, create)


def return_sale(run, key, original, shift, day, time):
	from posawesome.posawesome.api.posapp import submit_invoice, update_invoice

	def create():
		orig = frappe.get_doc("Sales Invoice", original)
		row = orig.items[0]
		qty = 1 if flt(row.qty) >= 1 else flt(row.qty)
		payload = {
			"doctype": "Sales Invoice",
			"is_pos": 1,
			"is_return": 1,
			"return_against": orig.name,
			"company": orig.company,
			"pos_profile": orig.pos_profile,
			"customer": orig.customer,
			"currency": orig.currency,
			"selling_price_list": orig.selling_price_list,
			"posting_date": str(getdate(day)),
			"posting_time": clip(day, time),
			"set_posting_time": 1,
			"update_stock": orig.update_stock,
			"posa_pos_opening_shift": shift,
			"posa_offline_id": sale_id(run, key),
			"items": [
				{
					"item_code": row.item_code,
					"qty": -qty,
					"stock_qty": -qty,
					"uom": row.uom,
					"conversion_factor": 1,
					"rate": row.rate,
					"price_list_rate": row.price_list_rate,
				}
			],
			"payments": [{"mode_of_payment": run.cache.mop.cash, "amount": 0, "default": 1}],
		}
		draft = update_invoice(json.dumps(payload, default=str))
		frappe.db.commit()
		inv = draft.as_dict(convert_dates_to_str=True)
		result = submit_invoice(json.dumps(inv, default=str), json.dumps({}))
		return ("Sales Invoice", result["name"])

	return run.ensure(key, create)


def replacement(run, key, original, shift):
	from posawesome.posawesome.api.exchange import create_exchange

	def create():
		orig = frappe.get_doc("Sales Invoice", original)
		row = next((r for r in orig.items if flt(r.qty) >= 1), None)
		if not row:
			return None
		res = create_exchange(
			json.dumps(
				{
					"original_invoice": orig.name,
					"exchange_type": "Replacement",
					"pos_opening_shift": shift,
					"client_ref": sale_id(run, key),
					"return_items": [{"row": row.name, "qty": 1}],
					"new_items": [{"row": row.name, "qty": 1}],
				}
			),
			orig.pos_profile,
		)
		return ("POS Item Exchange", res["exchange"])

	return run.ensure(key, create)


# ---------------------------------------------------------------------- retail extras
def retail_controls(run, profile, shift, day, key):
	"""Approvals, voids, no-sale and cash movements of one retail shift."""
	from posawesome.posawesome.api import supermarket as sm

	when = clip_dt(day, 13, 15)

	def approval(action, details, k):
		def create():
			res = sm.approve(
				profile,
				action,
				pin=data.MANAGER_PIN,
				details=json.dumps({**details, "pos_opening_shift": shift}),
			)
			if not res.get("approval"):
				return None
			frappe.db.set_value("POS Approval Log", res["approval"], "approved_on", when)
			return ("POS Approval Log", res["approval"])

		return run.ensure(f"{key}:approval:{k}", create)

	# a wrong PIN first: POS Awesome keeps the refusal
	def refused():
		before = set(
			frappe.get_all("POS Approval Log", {"pos_profile": profile, "status": "Refused"}, pluck="name")
		)
		try:
			sm.approve(
				profile,
				"price",
				pin="0000",
				details=json.dumps({"pos_opening_shift": shift, "reason": "demo wrong PIN"}),
			)
		except Exception:
			frappe.local.message_log = []
		frappe.cache().delete_value(sm._fail_key())
		after = set(
			frappe.get_all("POS Approval Log", {"pos_profile": profile, "status": "Refused"}, pluck="name")
		)
		new = sorted(after - before)
		return ("POS Approval Log", new[0]) if new else None

	run.ensure(f"{key}:approval:refused", refused)
	approval(
		"price",
		{
			"item_code": "G2-BK-002",
			"item_name": "Chocolate Fudge Cake 2 lb",
			"old_value": 2200,
			"new_value": 2000,
			"reason": "Slightly damaged box",
		},
		"price",
	)
	void_ok = approval(
		"line_void",
		{"item_code": "G2-GR-002", "qty": 1, "amount": 620, "reason": "Wrong Item Scanned"},
		"line-void",
	)
	cart_ok = approval("cart_void", {"amount": 1340, "reason": "Customer Changed Mind"}, "cart-void")
	drawer_ok = approval("no_sale", {"reason": "Change for customer"}, "no-sale")
	pickup_ok = approval("cash_pickup", {"amount": 20000}, "pickup")
	out_ok = approval("cash_out", {"amount": 1500}, "cash-out")
	reason = "Wrong Item Scanned" if frappe.db.exists("POS Void Reason", "Wrong Item Scanned") else None

	def voids(kind, approval_name, items):
		def create():
			names = sm.log_void(
				profile,
				kind,
				reason=reason,
				items=json.dumps(items),
				approval=approval_name,
				sale_id=sale_id(run, f"{key}:{kind}"),
				remarks="Demo void",
			)
			for n in names:
				frappe.db.set_value("POS Void Log", n, {"pos_opening_shift": shift, "approved_on": when})
			for n in names[1:]:
				run.track(f"{key}:void:{kind}:{n}", ("POS Void Log", n))
			return ("POS Void Log", names[0]) if names else None

		return create

	run.ensure(
		f"{key}:void:line",
		voids(
			"Line Void",
			void_ok,
			[{"item_code": "G2-GR-002", "item_name": "Cooking Oil 1 L", "qty": 1, "rate": 620}],
		),
	)
	run.ensure(
		f"{key}:void:cart",
		voids(
			"Cart Void",
			cart_ok,
			[
				{"item_code": "G2-DY-001", "item_name": "Fresh Milk 1 L", "qty": 2, "rate": 230},
				{"item_code": "G2-BV-002", "item_name": "Cola 1.5 L", "qty": 4, "rate": 220},
			],
		),
	)

	def no_sale():
		name = sm.no_sale(
			profile, reason="Change for customer", approval=drawer_ok, client_id=sale_id(run, f"{key}:nosale")
		)
		frappe.db.set_value("POS Drawer Log", name, {"pos_opening_shift": shift, "opened_on": when})
		return ("POS Drawer Log", name)

	run.ensure(f"{key}:no-sale", no_sale)

	for kind, amount, appr, hour in (
		("Cash In", 5000, None, 10),
		("Cash Pickup", 20000, pickup_ok, 16),
		("Cash Out", 1500, out_ok, 18),
	):
		if kind != "Cash In" and not appr:
			continue

		def movement(kind=kind, amount=amount, appr=appr, hour=hour):
			return insert(
				{
					"doctype": "POS Cash Movement",
					"movement_type": kind,
					"amount": amount,
					"reason": {
						"Cash In": "Float top-up",
						"Cash Pickup": "Drawer above limit",
						"Cash Out": "Paid for ice",
					}[kind],
					"mode_of_payment": run.cache.mop.cash,
					"posting_date": getdate(day),
					"posting_time": clip(day, f"{hour}:00:00"),
					"pos_profile": profile,
					"pos_opening_shift": shift,
					"user": run.cache.users.get("cashier"),
					"company": run.cache.company,
					"approval": appr,
				},
				submit=True,
			)

		run.ensure(f"{key}:cash:{kind}", movement)

	if run.cache.expense_heads:
		r = rng(run, f"{key}:expense")
		heads = run.cache.expense_heads

		def expense():
			picks = [(heads[0], r.choice((300, 450, 600)))]
			if len(heads) > 1:
				picks.append((heads[1], r.choice((250, 400))))
			lines = [
				{
					"pos_expenses": h,
					"expense_description": f"{h} (demo)",
					"qty": 1,
					"rate": rate,
					"amount": rate,
				}
				for h, rate in picks
			]
			return insert(
				{
					"doctype": "POS Expense Invoice",
					"company": run.cache.company,
					"pos_opening_shift": shift,
					"expense_type": "External",
					"date": getdate(day),
					"mode_of_payment": run.cache.mop.cash,
					"posa_create_journal_entry": 1,
					"expense_detail": lines,
				},
				submit=True,
			)

		run.ensure(f"{key}:expense", expense)


# ---------------------------------------------------------------------- one day
def retail_day(run, day, n_sales, last):
	profile = run.cache.retail
	key = f"posday:{getdate(day)}:retail"
	shift = open_shift(run, profile, day, key)
	if not shift:
		return []
	r = rng(run, key)
	customers = [c for c in run.cache.customers if frappe.db.exists("Customer", c)]
	groups = ["Bakery", "Sweets", "Grocery", "Dairy", "Beverages", "Fresh Produce"]
	plans = [
		"cash",
		"cash",
		"cash_change",
		run.cache.mop.card,
		"split",
		run.cache.mop.jazzcash or "cash",
		run.cache.mop.easypaisa or "cash",
	]
	sales = []
	for i in range(n_sales):
		t = f"{10 + (i * 11) // max(n_sales, 1):02d}:{(i * 7) % 60:02d}:00"
		cust = data.WALK_IN if r.random() < 0.6 else r.choice(customers[1:])
		lines = _lines(run, r, groups, r.choice((1, 2, 3, 4)))
		extra = {}
		if i == 1:
			lines.append((run.cache.items["G2-BV-002"], 3))  # buy-2-get-1 cola basket
		if i == 2 and frappe.db.exists("Item", "G2-DY-002"):
			lines.append((run.cache.items["G2-DY-002"], 2))  # batch item, picked by posa_auto_set_batch
		payload = invoice_payload(run, profile, shift, day, t, cust, lines, f"{key}:sale:{i}", **extra)
		if i == 3 and run.cache.coupons.get("welcome"):
			payload["additional_discount_percentage"] = 10
			payload["posa_coupons"] = [
				{
					"coupon": run.cache.coupons["welcome"],
					"pos_offer": run.cache.offers["welcome_coupon"],
					"coupon_code": "G2WELCOME",
					"type": "Promotional",
					"applied": 1,
				}
			]
			payload["posa_offers"] = [
				{
					"offer_name": run.cache.offers["welcome_coupon"],
					"apply_on": "Transaction",
					"offer": "Grand Total",
					"offer_applied": 1,
					"coupon": run.cache.coupons["welcome"],
					"coupon_based": 1,
					"row_id": "coupon-1",
				}
			]
		if i == 4 and run.cache.delivery_charges and cust != data.WALK_IN:
			payload["posa_delivery_charges"] = run.cache.delivery_charges
			payload["posa_delivery_charges_rate"] = 150
			payload["posa_notes"] = "Deliver after 6 pm"
		plan = plans[i % len(plans)]
		name = pos_sale(run, f"{key}:sale:{i}", payload, plan=plan)
		if name:
			sales.append(name)

	# delivery order (posa_delivery_date -> Sales Order) and a credit sale, once
	if day == demo_dates(run)[0]:
		cust = customers[3] if len(customers) > 3 else data.WALK_IN
		payload = invoice_payload(
			run,
			profile,
			shift,
			day,
			"17:30:00",
			cust,
			[(run.cache.items["G2-BK-002"], 1), (run.cache.items["G2-BK-008"], 2)],
			f"{key}:order",
			posa_delivery_date=str(add_days(day, 1)),
			posa_notes="Birthday cake: write 'Happy Birthday Sana'",
		)
		pos_sale(run, f"{key}:delivery-order", payload, plan="cash")
		corp = next((c for c in customers if "Mart" in c), customers[-1])
		payload = invoice_payload(
			run, profile, shift, day, "18:10:00", corp, _lines(run, r, ["Grocery"], 3), f"{key}:credit"
		)
		pos_sale(run, f"{key}:credit-sale", payload, plan="credit")

	offline_sale(
		run, f"{key}:offline", profile, shift, day, "19:45:00", _lines(run, r, ["Bakery", "Beverages"], 2)
	)

	previous = run.cache.get("retail_sales") or []
	if previous:
		return_sale(run, f"{key}:return", previous[0], shift, day, "20:15:00")
	retail_controls(run, profile, shift, day, key)

	if last:
		# a held cart for the open shift, and an item replacement made today
		payload = invoice_payload(
			run,
			profile,
			shift,
			day,
			"20:40:00",
			data.WALK_IN,
			_lines(run, r, ["Grocery", "Dairy"], 2),
			f"{key}:held",
		)
		pos_sale(run, f"{key}:held-draft", payload, submit=False)
		if sales:
			replacement(run, f"{key}:replacement", sales[-1], shift)
	else:
		close_shift(run, shift, day, key, short=50 if r.random() < 0.5 else 0)
	run.cache.retail_sales = sales
	return sales


def restaurant_day(run, day, n_sales, last):
	profile = run.cache.restaurant
	key = f"posday:{getdate(day)}:restaurant"
	shift = open_shift(run, profile, day, key)
	if not shift:
		return []
	r = rng(run, key)
	tables = [t for t in run.cache.tables if t.seats]
	waiter = run.cache.users.get("waiter")
	order_types = run.cache.order_types
	sales = []
	courses = {
		"Restaurant Starters": "G2 Starters",
		"Restaurant Mains": "G2 Mains",
		"Restaurant Bread": "G2 Mains",
		"Restaurant Drinks": "G2 Drinks",
		"Restaurant Desserts": "G2 Desserts",
	}
	for i in range(n_sales):
		t = f"{12 + (i * 10) // max(n_sales, 1):02d}:{(i * 13) % 60:02d}:00"
		kind = ("Dine In", "Dine In", "Take Away", "Dine In", "Delivery")[i % 5]
		lines = _lines(run, r, ["Restaurant Starters", "Restaurant Mains"], r.choice((1, 2)))
		lines += _lines(
			run, r, ["Restaurant Bread", "Restaurant Drinks", "Restaurant Desserts"], r.choice((2, 3))
		)
		extra = {"posa_kot_on_each_save": 1, "custom_allow_kot": 1}
		for j, (it, _q) in enumerate(lines):
			row = (
				{"posa_course": courses.get(it.group)}
				if frappe.db.exists("POS Course", courses.get(it.group) or "-")
				else {}
			)
			if it.group == "Restaurant Mains":
				row["posa_modifiers"] = r.choice(("Mild", "Medium", "Hot"))
			row["posa_seat"] = (j % 4) + 1 if kind == "Dine In" else 0
			extra[f"row{j}"] = row
		if kind in order_types:
			extra["posa_order_type"] = kind
		if kind == "Dine In" and tables:
			table = tables[i % len(tables)]
			extra.update(
				posa_service_zone=table.zone,
				posa_service_table=table.name,
				posa_covers=min(table.seats, r.choice((2, 3, 4))),
				posa_waiter=waiter,
			)
		elif run.cache.zones:
			extra["posa_service_zone"] = run.cache.zones[0]
		cust = data.WALK_IN if r.random() < 0.7 else r.choice(run.cache.customers[1:])
		payload = invoice_payload(run, profile, shift, day, t, cust, lines, f"{key}:sale:{i}", **extra)
		plan = (run.cache.mop.cash, run.cache.mop.card, "split", run.cache.mop.jazzcash or "cash")[i % 4]
		hold = last and i == n_sales - 1  # an open check on the floor today
		name = pos_sale(run, f"{key}:sale:{i}", payload, plan=plan, submit=not hold)
		if name and not hold:
			sales.append(name)

	# Buffet: zero-rated production line allowed by the profile
	if frappe.db.exists("Item", "G2-SV-001"):
		payload = invoice_payload(
			run,
			profile,
			shift,
			day,
			"17:00:00",
			data.WALK_IN,
			[(run.cache.items["G2-SV-001"], 4)],
			f"{key}:buffet",
			posa_order_type="Dine In" if "Dine In" in order_types else None,
		)
		name = pos_sale(run, f"{key}:buffet", payload, plan=run.cache.mop.cash)
		if name:
			sales.append(name)

	for n, inv in enumerate(sales[:2]):

		def feedback(inv=inv, n=n):
			si = frappe.db.get_value("Sales Invoice", inv, ["customer", "posa_service_table"], as_dict=True)
			return insert(
				{
					"doctype": "POS Guest Feedback",
					"sales_invoice": inv,
					"customer": si.customer,
					"guest_name": si.customer,
					"pos_profile": profile,
					"service_table": si.posa_service_table,
					"waiter": waiter,
					"source": "Staff",
					"food_rating": (1.0, 0.8)[n],
					"service_rating": (0.8, 0.6)[n],
					"ambience_rating": (1.0, 0.8)[n],
					"comments": ("Karahi was excellent", "Service was a bit slow")[n],
				}
			)

		run.ensure(f"{key}:feedback:{n}", feedback)

	# kitchen board: move the day's tickets along
	for n, kt in enumerate(
		frappe.get_all(
			"Kitchen Ticket", {"sales_invoice": ["in", sales or ["-"]]}, pluck="name", order_by="creation"
		)
	):
		frappe.db.set_value(
			"Kitchen Ticket", kt, "status", "Served" if not last else ("Ready", "Preparing", "New")[n % 3]
		)
	for qt in frappe.get_all("Queue Ticket", {"sales_invoice": ["in", sales or ["-"]]}, pluck="name"):
		frappe.db.set_value("Queue Ticket", qt, "status", "Served" if not last else "Preparing")
	frappe.db.commit()

	if not last:
		close_shift(run, shift, day, key)
	return sales


def track_auto_documents(run):
	"""Kitchen and queue tickets, journal entries etc. that POS Awesome made."""
	invoices = [r.ref_name for r in run.records() if r.ref_doctype == "Sales Invoice"]
	if not invoices:
		return
	for doctype in ("Kitchen Ticket", "Queue Ticket"):
		for name in frappe.get_all(doctype, {"sales_invoice": ["in", invoices]}, pluck="name"):
			if not run.get(f"auto:{doctype}:{name}"):
				run.track(f"auto:{doctype}:{name}", (doctype, name))
	for so in frappe.get_all(
		"Sales Invoice Item",
		{"parent": ["in", invoices], "sales_order": ["is", "set"]},
		pluck="sales_order",
		distinct=True,
	):
		if not run.get(f"auto:Sales Order:{so}"):
			run.track(f"auto:Sales Order:{so}", ("Sales Order", so))


def run_all(run):
	days = demo_dates(run)
	n = max(cint(run.params.get("sales_per_shift") or 8), 3)
	run.log(f"POS trading: {len(days)} day(s), about {n} sales per shift per profile...")
	with controlled_jobs():
		for i, day in enumerate(days):
			last = i == len(days) - 1 and not run.params.get("close_today")
			if run.cache.retail:
				retail_day(run, day, n, last)
			if run.cache.restaurant:
				restaurant_day(run, day, max(n - 2, 3), last)
			run.log(f"  {day}: done")
		track_auto_documents(run)
	# tables of closed checks back to Available
	for t in run.cache.tables or []:
		open_check = frappe.db.exists("Sales Invoice", {"posa_service_table": t.name, "docstatus": 0})
		frappe.db.set_value(
			"Service Table",
			t.name,
			{"status": "Occupied" if open_check else "Available", "occupied": 1 if open_check else 0},
		)
	frappe.db.commit()
