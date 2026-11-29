"""Registry of everything a demo run creates.

One G2 Demo Run per generation; one G2 Demo Record per document it made. Every
document goes through ``Run.ensure``:

    key already recorded and the document still exists  -> reuse it (re-running resumes)
    else                                                 -> create it, record it, commit

A failure never stops the run. ``ensure`` rolls back the failing step, records
the error against its key and returns None, so the rest of the demo is still
generated; the run ends "Completed with Errors" and lists what failed. Callers
that cannot continue without a document pass ``required=True``.
"""

import json
import traceback
from collections.abc import Callable

import frappe
from frappe.utils import now_datetime

DONE = ("Created", "Submitted")


class Run:
	def __init__(self, name: str, log: Callable[[str], None] | None = None):
		self.doc = frappe.get_doc("G2 Demo Run", name)
		self.params = frappe._dict(json.loads(self.doc.params or "{}"))
		self._seq = frappe.db.sql("select max(seq) from `tabG2 Demo Record` where run=%s", name)[0][0] or 0
		self._log = log or print
		self.lines: list[str] = []
		self.cache = frappe._dict()  # names shared between generators (accounts, items, profiles...)

	@property
	def name(self) -> str:
		return self.doc.name

	@classmethod
	def create(cls, params: dict, log=None) -> "Run":
		doc = frappe.get_doc(
			{
				"doctype": "G2 Demo Run",
				"status": "Planned",
				"days": params.get("days"),
				"seed": params.get("seed"),
				"params": json.dumps(params, indent=1, default=str),
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
		return cls(doc.name, log=log)

	# ------------------------------------------------------------------ status
	def log(self, text: str):
		self.lines.append(f"{now_datetime().strftime('%H:%M:%S')} {text}")
		self._log(text)

	def set_status(self, status: str, **values):
		values["status"] = status
		if status == "Running" and not self.doc.started_at:
			values["started_at"] = now_datetime()
		if status in ("Completed", "Completed with Errors", "Failed", "Uninstalled"):
			values["finished_at"] = now_datetime()
		if self.lines:
			values["log"] = "\n".join(((self.doc.log or "").splitlines() + self.lines)[-2000:])
			self.lines = []
		self.doc.db_set(values)
		frappe.db.commit()

	def update_params(self, **values):
		self.params.update(values)
		self.doc.db_set("params", json.dumps(self.params, indent=1, default=str))

	def set_company(self, company: str):
		self.update_params(company=company)
		self.doc.db_set("company", company)

	# ------------------------------------------------------------------ records
	def _record(self, key: str, doctype: str | None, name: str | None, state: str, error: str | None = None):
		self._seq += 1
		frappe.get_doc(
			{
				"doctype": "G2 Demo Record",
				"run": self.name,
				"seq": self._seq,
				"plan_key": key[:140],
				"ref_doctype": doctype,
				"ref_name": name,
				"state": state,
				"error": (error or "")[:2000] or None,
			}
		).db_insert()

	def get(self, key: str) -> str | None:
		row = frappe.db.get_value(
			"G2 Demo Record",
			{"run": self.name, "plan_key": key[:140], "state": ["in", DONE]},
			["ref_doctype", "ref_name"],
			as_dict=True,
			order_by="seq desc",
		)
		if row and row.ref_name and frappe.db.exists(row.ref_doctype, row.ref_name):
			return row.ref_name
		return None

	def track(self, key: str, doc) -> str:
		"""Record a document that another app created for us (e.g. a POS API)."""
		if doc is None:
			return None
		if isinstance(doc, tuple):
			doctype, name = doc
			if not name:
				return None
			docstatus = frappe.db.get_value(doctype, name, "docstatus") or 0
		else:
			doctype, name, docstatus = doc.doctype, doc.name, doc.docstatus
		self._record(key, doctype, name, "Submitted" if docstatus == 1 else "Created")
		frappe.db.commit()
		return name

	def ensure(self, key: str, create: Callable, required: bool = False) -> str | None:
		"""Run ``create`` once per key and return the document name (None on failure).

		``create`` returns a Document, a (doctype, name) tuple, or None (nothing to make).
		"""
		existing = self.get(key)
		if existing:
			return existing
		try:
			result = create()
			if result is None:
				frappe.db.commit()
				return None
			name = self.track(key, result)
			return name
		except Exception as e:
			frappe.db.rollback()
			frappe.local.message_log = []
			message = f"{type(e).__name__}: {frappe.utils.strip_html(str(e))}"
			self._record(key, None, None, "Failed", f"{message}\n{traceback.format_exc(limit=6)}")
			frappe.db.commit()
			self.log(f"  ! {key}: {message[:300]}")
			if required:
				raise
			return None

	# ------------------------------------------------------------------ reports
	def records(self, states=DONE, reverse=False):
		return frappe.get_all(
			"G2 Demo Record",
			filters={"run": self.name, "state": ["in", states]},
			fields=["name", "seq", "plan_key", "ref_doctype", "ref_name", "state"],
			order_by=f"seq {'desc' if reverse else 'asc'}",
			limit_page_length=0,
		)

	def set_record_state(self, record: str, state: str, error: str | None = None):
		frappe.db.set_value(
			"G2 Demo Record",
			record,
			{"state": state, "error": (error or "")[:2000] or None},
			update_modified=False,
		)

	def failures(self) -> list[tuple[str, str]]:
		"""Keys whose latest record failed."""
		rows = frappe.db.sql(
			"""select r.plan_key, r.error from `tabG2 Demo Record` r
			join (select plan_key, max(seq) seq from `tabG2 Demo Record` where run=%s group by plan_key) last
				on last.plan_key = r.plan_key and last.seq = r.seq
			where r.run=%s and r.state='Failed' order by r.seq""",
			(self.name, self.name),
		)
		return [(k, (e or "").splitlines()[0] if e else "") for k, e in rows]

	def counts(self) -> dict[str, dict[str, int]]:
		rows = frappe.db.sql(
			"""select ref_doctype, state, count(*) from `tabG2 Demo Record`
			where run=%s and state in ('Created', 'Submitted') group by ref_doctype, state""",
			self.name,
		)
		out: dict = {}
		for doctype, state, n in rows:
			out.setdefault(doctype, {})[state] = n
		return out

	def summary_text(self) -> str:
		lines = []
		for doctype, states in sorted(self.counts().items()):
			lines.append(f"{doctype}: " + ", ".join(f"{n} {s.lower()}" for s, n in sorted(states.items())))
		return "\n".join(lines)


def active_run() -> str | None:
	return frappe.db.get_value(
		"G2 Demo Run",
		{
			"status": [
				"in",
				("Planned", "Running", "Completed", "Completed with Errors", "Failed", "Uninstalling"),
			]
		},
		"name",
		order_by="creation desc",
	)
