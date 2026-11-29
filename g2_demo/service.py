"""Install (generate) and status, shared by the CLI and the desk."""

import random

import frappe
from frappe.utils import cint

from g2_demo.registry import Run, active_run

STEPS = (
	("setup", "g2_demo.generators.setup.run_all"),
	("masters", "g2_demo.generators.masters.run_all"),
	("erp", "g2_demo.generators.erp.run_all"),
	("pos_setup", "g2_demo.generators.pos_setup.run_all"),
	("pos_sim", "g2_demo.generators.pos_sim.run_all"),
	("misc", "g2_demo.generators.misc.run_all"),
)


class G2DemoError(frappe.ValidationError):
	pass


def check_ready():
	apps = frappe.get_installed_apps()
	missing = [a for a in ("erpnext", "posawesome") if a not in apps]
	if missing:
		raise G2DemoError(f"Install {', '.join(missing)} on this site first")
	if not frappe.db.get_single_value("System Settings", "setup_complete"):
		raise G2DemoError("Finish the setup wizard first")


def install(
	days=3, sales_per_shift=8, company=None, seed=None, close_today=False, resume=None, log=print
) -> str:
	check_ready()
	frappe.set_user("Administrator")
	if resume:
		run = Run(resume, log=log)
	else:
		current = active_run()
		if current and frappe.db.get_value("G2 Demo Run", current, "status") != "Uninstalled":
			raise G2DemoError(
				f"{current} is still installed. Remove it first (bench g2-demo uninstall) or resume it (--resume {current})"
			)
		run = Run.create(
			{
				"days": max(cint(days), 1),
				"sales_per_shift": max(cint(sales_per_shift), 3),
				"company": company,
				"seed": cint(seed) if seed is not None else random.randint(1, 10**6),
				"close_today": int(bool(close_today)),
			},
			log=log,
		)
	run.log(
		f"Started {run.name}: {run.params.days} day(s) of POS trading, {run.params.sales_per_shift} sales per shift"
	)
	run.set_status("Running")
	try:
		for _label, path in STEPS:
			frappe.get_attr(path)(run)
			run.set_status("Running")
	except Exception:
		frappe.db.rollback()
		run.log(frappe.get_traceback())
		run.set_status("Failed", error=frappe.get_traceback())
		raise
	failures = run.failures()
	run.doc.db_set(
		{
			"summary": run.summary_text(),
			"failures": "\n".join(f"{k}: {e}" for k, e in failures) or None,
		}
	)
	status = "Completed with Errors" if failures else "Completed"
	total = sum(sum(v.values()) for v in run.counts().values())
	run.log(
		f"{run.name} {status.lower()}: {total} documents in {run.cache.company}"
		+ (f", {len(failures)} step(s) failed" if failures else "")
	)
	run.set_status(status)
	return run.name


def status_lines(run_name=None) -> list[str]:
	name = run_name or active_run()
	if not name:
		return ["No G2 demo is installed."]
	run = Run(name)
	lines = [f"{run.name}: {run.doc.status}, company {run.doc.company or '-'}, {run.doc.days} day(s)"]
	lines += ["  " + line for line in run.summary_text().splitlines()]
	failures = run.failures()
	if failures:
		lines.append(f"Failed steps ({len(failures)}):")
		lines += [f"  {k}: {e[:200]}" for k, e in failures]
	return lines
