"""bench --site <site> g2-demo install | verify | status | uninstall"""

import click
import frappe
from frappe.commands import get_site, pass_context


def _connect(context):
	site = get_site(context)
	frappe.init(site=site)
	frappe.connect()
	return site


@click.group("g2-demo")
def g2_demo():
	"""Demo and test data for ERPNext and POS Awesome."""


@g2_demo.command("install")
@click.option("--days", default=3, show_default=True, help="Days of POS trading, ending today")
@click.option("--sales-per-shift", default=8, show_default=True, help="POS sales per shift and POS Profile")
@click.option(
	"--company", default=None, help="Use this existing company instead of creating G2 Demo Foods (Pvt) Ltd"
)
@click.option("--seed", default=None, type=int, help="Random seed, to repeat a demo exactly")
@click.option(
	"--close-today", is_flag=True, default=False, help="Close today's shifts too (default: leave them open)"
)
@click.option("--resume", default=None, help="Continue a run that stopped (e.g. G2-DEMO-00001)")
@pass_context
def install(context, days, sales_per_shift, company, seed, close_today, resume):
	"""Generate the demo company, its ERPNext documents and POS Awesome test documents."""
	from g2_demo.service import G2DemoError
	from g2_demo.service import install as do_install

	_connect(context)
	try:
		name = do_install(
			days=days,
			sales_per_shift=sales_per_shift,
			company=company,
			seed=seed,
			close_today=close_today,
			resume=resume,
			log=click.echo,
		)
		click.echo(f"Check it with: bench g2-demo verify. Remove it with: bench g2-demo uninstall ({name}).")
	except G2DemoError as e:
		click.secho(str(e), fg="red")
		raise SystemExit(1)
	finally:
		frappe.destroy()


@g2_demo.command("verify")
@pass_context
def verify(context):
	"""Check POS Awesome coverage, ledgers and shifts of the installed demo."""
	from g2_demo.verify import verify as do_verify

	_connect(context)
	try:
		ok = do_verify(log=click.echo)
	finally:
		frappe.destroy()
	raise SystemExit(0 if ok else 1)


@g2_demo.command("status")
@pass_context
def status(context):
	"""What the installed demo contains."""
	from g2_demo.service import status_lines

	_connect(context)
	try:
		for line in status_lines():
			click.echo(line)
	finally:
		frappe.destroy()


@g2_demo.command("uninstall")
@click.option("--yes", is_flag=True, default=False, help="Do not ask for confirmation")
@click.option("--run", "run_name", default=None, help="The run to remove (default: the installed one)")
@pass_context
def uninstall(context, yes, run_name):
	"""Remove the demo: its company, transactions and the records it created."""
	from g2_demo.uninstall import uninstall as do_uninstall

	_connect(context)
	try:
		if not yes:
			click.confirm(
				"This deletes the demo company with ALL its transactions (including any you added) "
				"and the records the demo created. Continue?",
				abort=True,
			)
		kept = do_uninstall(run_name, log=click.echo)
		if kept:
			click.secho(f"{len(kept)} record(s) could not be removed; see the run's log.", fg="yellow")
	finally:
		frappe.destroy()


commands = [g2_demo]
