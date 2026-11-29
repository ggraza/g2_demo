"""Small helpers shared by the generators."""

import random
from datetime import date, datetime, time, timedelta

import frappe
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, nowdate


def rng(run, purpose: str) -> random.Random:
	"""A deterministic random stream per purpose."""
	return random.Random(f"{run.params.seed}:{purpose}")


def insert(doc: dict, submit: bool = False, **flags):
	d = frappe.get_doc(doc)
	d.flags.ignore_permissions = True
	for k, v in flags.items():
		d.flags[k] = v
	d.insert()
	if submit:
		d.submit()
	return d


def save_submit(doc, submit=True):
	doc.flags.ignore_permissions = True
	doc.insert() if doc.is_new() else doc.save()
	if submit:
		doc.submit()
	return doc


def abbr(run) -> str:
	return run.cache.abbr


def wh(run, key: str) -> str:
	return run.cache.warehouses[key]


def demo_dates(run) -> list[date]:
	"""The POS trading days: the last ``days`` days, ending today."""
	days = max(cint(run.params.days), 1)
	today = getdate(nowdate())
	return [getdate(add_days(today, -i)) for i in range(days - 1, -1, -1)]


def start_date(run) -> date:
	"""A few days before the first trading day: stock arrives then."""
	return getdate(add_days(demo_dates(run)[0], -4))


def at(day, hour: int, minute: int = 0) -> datetime:
	return datetime.combine(getdate(day), time(hour, minute))


def find_account(company: str, names: list[str], **filters) -> str | None:
	abbr_ = frappe.get_cached_value("Company", company, "abbr")
	for n in names:
		full = f"{n} - {abbr_}"
		if frappe.db.exists("Account", full):
			return full
	if filters:
		return frappe.db.get_value("Account", {"company": company, **filters}, "name", order_by="lft")
	return None


def ensure_account(run, key, company, account_name, parent_names, parent_filters, **fields) -> str | None:
	existing = find_account(company, [account_name])
	if existing:
		return existing
	parent = find_account(company, parent_names, **parent_filters)
	if not parent:
		frappe.throw(f"No parent account for {account_name} in {company}")
	return run.ensure(
		key,
		lambda: insert(
			{
				"doctype": "Account",
				"account_name": account_name,
				"company": company,
				"parent_account": parent,
				"is_group": 0,
				**fields,
			}
		),
	)


def tree_parent(run, doctype: str, parent_field: str, root_name: str, name_field: str) -> str | None:
	"""A group node to put new tree records under (NestedSet allows one root)."""
	roots = frappe.get_all(doctype, filters={parent_field: ["in", ["", None]]}, fields=["name", "is_group"])
	for r in roots:
		if cint(r.is_group):
			return r.name
	if roots:
		return None  # a single leaf root exists: new records go beside it would fail; caller decides
	return run.ensure(
		f"tree:{doctype}:root",
		lambda: insert({"doctype": doctype, name_field: root_name, "is_group": 1}),
	)


def money(value) -> float:
	return flt(value, 2)


def chunks(seq, n):
	for i in range(0, len(seq), n):
		yield seq[i : i + n]


def ean13(body12: str) -> str:
	digits = [int(c) for c in body12]
	check = (10 - (sum(digits[0::2]) + 3 * sum(digits[1::2])) % 10) % 10
	return body12 + str(check)


def hours_after(dt: datetime, hours: float) -> datetime:
	return dt + timedelta(hours=hours)


def clip(day, hhmmss: str) -> str:
	"""A time of day, but never later than now on today's date (no sales in the future)."""
	planned = get_datetime(f"{getdate(day)} {hhmmss}")
	now = now_datetime()
	if planned <= now:
		return hhmmss
	start = get_datetime(f"{getdate(day)} 00:01:00")
	t = max(start, now - timedelta(minutes=1))
	return t.strftime("%H:%M:%S")


def clip_dt(day, hour, minute=0):
	return get_datetime(f"{getdate(day)} {clip(day, f'{hour:02d}:{minute:02d}:00')}")
