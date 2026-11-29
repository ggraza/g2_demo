"""Checks after generation: POS Awesome coverage, ledgers, shifts."""

import frappe
from frappe.utils import flt

from g2_demo.registry import Run, active_run

# POS Awesome doctypes this app does not fill, and why
NOT_GENERATED = {
	"Role Permissions Manager": "changes the site's role permissions",
	"Mpesa C2B Register URL": "needs real M-Pesa settings",
	"Mpesa Payment Register": "filled by M-Pesa callbacks",
	"User Login Activity": "filled by logins",
	"POS Theme Log": "filled when a cashier changes theme",
	"POS Theme": "shipped by POS Awesome (standard themes)",
}


def pos_doctypes():
	return frappe.get_all(
		"DocType",
		filters={"module": "POSAwesome", "istable": 0, "issingle": 0},
		pluck="name",
		order_by="name",
	)


def coverage(run) -> list[tuple[str, int, str]]:
	by_type = {}
	for doctype, states in run.counts().items():
		by_type[doctype] = sum(states.values())
	out = []
	for doctype in pos_doctypes():
		n = by_type.get(doctype, 0)
		if not n and frappe.db.table_exists(doctype):
			# made by POS Awesome without our registry (logs, tickets, standard records)
			meta = frappe.get_meta(doctype)
			if meta.has_field("company") and run.doc.company:
				n = frappe.db.count(doctype, {"company": run.doc.company})
			elif meta.has_field("pos_profile"):
				profiles = [r.ref_name for r in run.records() if r.ref_doctype == "POS Profile"]
				n = frappe.db.count(doctype, {"pos_profile": ["in", profiles or ["-"]]})
		note = NOT_GENERATED.get(doctype, "" if n else "missing")
		out.append((doctype, n, note))
	return out


def ledger_checks(company) -> list[tuple[str, bool, str]]:
	checks = []
	debit, credit = frappe.db.sql(
		"select coalesce(sum(debit),0), coalesce(sum(credit),0) from `tabGL Entry` where company=%s and is_cancelled=0",
		company,
	)[0]
	checks.append(
		(
			"GL debits equal credits",
			abs(flt(debit) - flt(credit)) < 0.5,
			f"{flt(debit):,.2f} / {flt(credit):,.2f}",
		)
	)
	open_shifts = frappe.db.count("POS Opening Shift", {"company": company, "status": "Open", "docstatus": 1})
	closed = frappe.db.count("POS Closing Shift", {"company": company, "docstatus": 1})
	checks.append(("Closed shifts", closed > 0, f"{closed} closed, {open_shifts} open (today)"))
	pos_sales = frappe.db.count(
		"Sales Invoice", {"company": company, "is_pos": 1, "docstatus": 1, "is_return": 0}
	)
	returns = frappe.db.count(
		"Sales Invoice", {"company": company, "is_pos": 1, "docstatus": 1, "is_return": 1}
	)
	checks.append(("POS sales submitted", pos_sales > 0, f"{pos_sales} sales, {returns} returns"))
	negative = frappe.db.sql(
		"""select count(*) from `tabBin` b join tabWarehouse w on w.name=b.warehouse
		where w.company=%s and b.actual_qty < 0""",
		company,
	)[0][0]
	checks.append(("No negative stock", not negative, f"{negative} bins below zero"))
	return checks


def verify(run_name=None, log=print) -> bool:
	name = run_name or active_run()
	if not name:
		log("No G2 demo is installed.")
		return False
	run = Run(name)
	ok = True
	log(f"{run.name} ({run.doc.status}) in {run.doc.company}")
	log("\nPOS Awesome doctypes:")
	for doctype, n, note in coverage(run):
		mark = "ok " if n or doctype in NOT_GENERATED else "-- "
		if not n and doctype not in NOT_GENERATED:
			ok = False
		log(f"  {mark}{doctype}: {n}{('  (' + note + ')') if note else ''}")
	if run.doc.company and frappe.db.exists("Company", run.doc.company):
		log("\nChecks:")
		for label, passed, detail in ledger_checks(run.doc.company):
			ok = ok and passed
			log(f"  {'ok ' if passed else 'FAIL'} {label}: {detail}")
	failures = run.failures()
	if failures:
		ok = False
		log(f"\n{len(failures)} generation step(s) failed:")
		for k, e in failures:
			log(f"  {k}: {e[:240]}")
	return ok
