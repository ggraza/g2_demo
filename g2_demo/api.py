"""Desk actions (G2 Demo Run list): generate and remove as background jobs."""

import frappe
from frappe import _

JOB_ID = "g2-demo"


def has_app_permission():
	return "System Manager" in frappe.get_roles()


def _check():
	if not has_app_permission():
		frappe.throw(_("Only a System Manager can generate or remove demo data"), frappe.PermissionError)


def _job_active():
	from frappe.utils.background_jobs import is_job_enqueued

	try:
		return is_job_enqueued(JOB_ID)
	except Exception:
		return False


@frappe.whitelist()
def start_install(days=3, sales_per_shift=8, company=None, close_today=0):
	_check()
	if _job_active():
		frappe.throw(_("A G2 demo job is already running"))
	frappe.enqueue(
		"g2_demo.api.install_job",
		queue="long",
		timeout=7200,
		job_id=JOB_ID,
		days=int(days or 3),
		sales_per_shift=int(sales_per_shift or 8),
		company=company or None,
		close_today=int(close_today or 0),
	)
	return _("Generating the demo in the background. Refresh this list in a few minutes.")


@frappe.whitelist()
def start_uninstall(run=None):
	_check()
	if _job_active():
		frappe.throw(_("A G2 demo job is already running"))
	frappe.enqueue("g2_demo.api.uninstall_job", queue="long", timeout=7200, job_id=JOB_ID, run=run)
	return _("Removing the demo in the background.")


def install_job(days, sales_per_shift, company=None, close_today=0):
	from g2_demo.service import install

	install(
		days=days,
		sales_per_shift=sales_per_shift,
		company=company,
		close_today=close_today,
		log=frappe.logger("g2_demo").info,
	)


def uninstall_job(run=None):
	from g2_demo.uninstall import uninstall

	uninstall(run, log=frappe.logger("g2_demo").info)
