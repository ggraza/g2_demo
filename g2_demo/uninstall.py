"""Remove a demo run.

1. POS Settings > Invoice Type back to what it was
2. POS logs that carry no company (approvals, voids, drawer, till, offline queue,
   feedback) for the demo POS Profiles
3. transactions
     demo's own company   ERPNext's Transaction Deletion Record for the company
     a company you keep   each registered transaction, newest first: cancel, delete
4. the rest of the registry, newest first; the company last
"""

from collections import defaultdict
from contextlib import contextmanager

import frappe

from g2_demo.registry import Run, active_run

LEDGERS = ("GL Entry", "Stock Ledger Entry", "Payment Ledger Entry")
PROFILE_LOGS = (
	"POS Approval Log",
	"POS Void Log",
	"POS Drawer Log",
	"POS Till Status",
	"POS Offline Invoice",
	"POS Guest Feedback",
	"Kitchen Ticket",
	"Queue Ticket",
	"POS Reservation",
)


@contextmanager
def inline_delete_jobs():
	original = frappe.enqueue

	def enqueue(method, *args, **kwargs):
		name = method if isinstance(method, str) else f"{method.__module__}.{method.__qualname__}"
		if name == "frappe.model.delete_doc.delete_dynamic_links":
			kwargs["now"] = True
			kwargs.pop("enqueue_after_commit", None)
		return original(method, *args, **kwargs)

	frappe.enqueue = enqueue
	try:
		yield
	finally:
		frappe.enqueue = original


def uninstall(run_name=None, log=print) -> list[str]:
	name = run_name or active_run()
	if not name:
		log("No G2 demo is installed.")
		return []
	frappe.set_user("Administrator")
	run = Run(name, log=log)
	company = run.doc.company
	own = bool(run.params.get("own_company")) and company and frappe.db.exists("Company", company)
	run.set_status("Uninstalling")
	kept: list[str] = []
	with inline_delete_jobs():
		restore_settings(run)
		profiles = [r.ref_name for r in run.records() if r.ref_doctype == "POS Profile"]
		delete_profile_logs(profiles, log)
		if own:
			delete_company_transactions(company, log)
		kept += remove_registered(run, log, transactions=not own)
		if own and frappe.db.exists("Company", company):
			release_company_links(company, log)
			try:
				frappe.delete_doc("Company", company, ignore_permissions=True)
				frappe.db.commit()
				log(f"Deleted company {company}")
			except Exception as e:
				frappe.db.rollback()
				kept.append(f"Company {company}: {e}")
	for rec in run.records(states=("Created", "Submitted", "Skipped")):
		if not (rec.ref_doctype and rec.ref_name and frappe.db.exists(rec.ref_doctype, rec.ref_name)):
			run.set_record_state(rec.name, "Deleted")
	frappe.db.commit()
	if kept:
		run.log(f"Kept {len(kept)} record(s):\n" + "\n".join(kept[:200]))
		run.set_status("Failed", error="Kept:\n" + "\n".join(kept))
	else:
		run.log(f"{run.name} removed")
		run.set_status("Uninstalled")
	return kept


def restore_settings(run):
	previous = run.params.get("previous_pos_invoice_type")
	if previous and frappe.get_meta("POS Settings").has_field("invoice_type"):
		frappe.db.set_single_value("POS Settings", "invoice_type", previous)
		frappe.db.commit()


def delete_profile_logs(profiles, log):
	if not profiles:
		return
	for doctype in PROFILE_LOGS:
		if not frappe.db.table_exists(doctype) or not frappe.get_meta(doctype).has_field("pos_profile"):
			continue
		names = frappe.get_all(doctype, {"pos_profile": ["in", profiles]}, pluck="name")
		for n in names:
			try:
				_force_delete(doctype, n)
			except Exception:
				frappe.db.rollback()
		if names:
			log(f"Deleted {len(names)} {doctype}")
	frappe.db.commit()


def _force_delete(doctype, name):
	"""Delete a POS log or ticket whatever its docstatus (they hold no ledger rows)."""
	meta = frappe.get_meta(doctype)
	for df in meta.get_table_fields():
		frappe.db.delete(df.options, {"parent": name, "parenttype": doctype})
	frappe.db.delete(doctype, {"name": name})


def delete_company_transactions(company, log):
	log(f"Deleting the transactions of {company} (Transaction Deletion Record)...")
	try:
		from erpnext.setup.demo import create_transaction_deletion_record

		create_transaction_deletion_record(company)
		frappe.db.commit()
	except Exception as e:
		frappe.db.rollback()
		log(f"  Transaction Deletion Record did not finish ({e}); removing documents one by one")


def _cancel_and_delete(doctype, name):
	doc = frappe.get_doc(doctype, name)
	if doc.docstatus == 1:
		doc.flags.ignore_permissions = True
		doc.flags.ignore_links = True
		if doctype == "POS Item Exchange":
			doc.cancellation_reason = "Demo data removed"
		doc.cancel()
	frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)


def remove_registered(run, log, transactions=True) -> list[str]:
	kept = []
	records = run.records(states=("Created", "Submitted", "Skipped"), reverse=True)
	log(f"Removing {len(records)} registered records...")
	passes = 2
	for attempt in range(passes):
		pending = []
		for rec in records:
			doctype, name = rec.ref_doctype, rec.ref_name
			if not (doctype and name and frappe.db.exists(doctype, name)):
				run.set_record_state(rec.name, "Deleted")
				continue
			if doctype == "Company":
				continue
			try:
				meta = frappe.get_meta(doctype)
				if meta.is_submittable:
					_cancel_and_delete(doctype, name)
				else:
					frappe.delete_doc(doctype, name, ignore_permissions=True)
				run.set_record_state(rec.name, "Deleted")
				frappe.db.commit()
			except Exception as e:
				frappe.db.rollback()
				frappe.local.message_log = []
				pending.append(rec)
				if attempt == passes - 1:
					reason = frappe.utils.strip_html(str(e))[:300]
					run.set_record_state(rec.name, "Skipped", reason)
					frappe.db.commit()
					kept.append(f"{doctype} {name}: {reason}")
		records = pending
		if not records:
			break
	return kept


def release_company_links(company, log=print):
	"""Child rows other records keep for the company (Mode of Payment accounts and the like)."""
	fields = frappe.db.sql(
		"""select parent, fieldname from tabDocField where fieldtype = 'Link' and options = 'Company'
		union select dt, fieldname from `tabCustom Field` where fieldtype = 'Link' and options = 'Company'"""
	)
	removed = defaultdict(int)
	for doctype, field in fields:
		if not frappe.db.table_exists(doctype):
			continue
		meta = frappe.get_meta(doctype)
		if not meta.istable or not meta.has_field(field):
			continue
		n = frappe.db.count(doctype, {field: company})
		if n:
			removed[doctype] += n
			frappe.db.delete(doctype, {field: company})
	if removed:
		log(
			"Removed rows kept for the company: "
			+ ", ".join(f"{k} ({n})" for k, n in sorted(removed.items()))
		)
	frappe.db.commit()
