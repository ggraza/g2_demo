"""Company, fiscal years, warehouses, price lists, accounts, banking, payment modes, users."""

import frappe
from frappe.utils import getdate

from g2_demo.config import data
from g2_demo.generators.utils import demo_dates, ensure_account, find_account, insert, start_date


def setup_company(run) -> str:
	company = run.params.get("company")
	if company and frappe.db.exists("Company", company):
		run.update_params(own_company=0)
	else:
		company = company or data.COMPANY_NAME
		if frappe.db.exists("Company", company):
			frappe.throw(f"Company {company} already exists; remove the earlier demo first or pass --company")

		def create():
			taken = set(frappe.get_all("Company", pluck="abbr"))
			ab = data.COMPANY_ABBR
			i = 2
			while ab in taken:
				ab, i = f"{data.COMPANY_ABBR}{i}", i + 1
			return insert(
				{
					"doctype": "Company",
					"company_name": company,
					"abbr": ab,
					"default_currency": data.CURRENCY,
					"country": data.COUNTRY,
					"create_chart_of_accounts_based_on": "Standard Template",
					"chart_of_accounts": "Standard",
					"enable_perpetual_inventory": 1,
					"company_description": data.DEMO_LABEL,
					"phone_no": "042-00000000",
					"email": "info@example.com",
				}
			)

		company = run.ensure("setup:company", create, required=True)
		run.update_params(own_company=1)
	run.set_company(company)
	load_company_cache(run, company)
	return company


def load_company_cache(run, company):
	c = frappe.get_cached_doc("Company", company)
	run.cache.company = company
	run.cache.abbr = c.abbr
	run.cache.currency = c.default_currency
	run.cache.cost_center = c.cost_center or frappe.db.get_value(
		"Cost Center", {"company": company, "is_group": 0}, "name", order_by="lft"
	)
	run.cache.cash_account = c.default_cash_account or find_account(
		company, ["Cash"], account_type="Cash", is_group=0
	)
	run.cache.receivable = c.default_receivable_account
	run.cache.payable = c.default_payable_account
	run.cache.write_off = (
		c.write_off_account or find_account(company, ["Write Off", "Round Off"]) or c.round_off_account
	)


def setup_fiscal_years(run):
	from erpnext.accounts.utils import FiscalYearError, get_fiscal_year

	company = run.cache.company
	for day in (start_date(run), demo_dates(run)[-1]):
		try:
			get_fiscal_year(day, company=company)
			continue
		except FiscalYearError:
			pass
		year = getdate(day).year
		start, end = f"{year}-01-01", f"{year}-12-31"
		overlapping = frappe.get_all(
			"Fiscal Year",
			filters={"year_start_date": ["<=", end], "year_end_date": [">=", start]},
			pluck="name",
		)
		label = f"{year} ({run.cache.abbr})" if overlapping else str(year)
		run.ensure(
			f"setup:fiscal-year:{year}",
			lambda label=label, start=start, end=end, overlapping=overlapping: insert(
				{
					"doctype": "Fiscal Year",
					"year": label,
					"year_start_date": start,
					"year_end_date": end,
					"companies": [{"company": company}] if overlapping else [],
				}
			),
		)


def setup_warehouses(run):
	company, ab = run.cache.company, run.cache.abbr
	parent = frappe.db.get_value(
		"Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["in", ["", None]]}, "name"
	) or frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}, "name")
	run.cache.warehouses = {}
	for key, wh_name in data.WAREHOUSES.items():
		full = f"{wh_name} - {ab}"
		if not frappe.db.exists("Warehouse", full):
			run.ensure(
				f"setup:warehouse:{key}",
				lambda wh_name=wh_name: insert(
					{
						"doctype": "Warehouse",
						"warehouse_name": wh_name,
						"company": company,
						"parent_warehouse": parent,
					}
				),
			)
		run.cache.warehouses[key] = full


def setup_price_lists(run):
	currency = run.cache.currency
	run.cache.price_lists = {}
	for key, name in data.PRICE_LISTS.items():
		if not frappe.db.exists("Price List", name):
			run.ensure(
				f"setup:price-list:{key}",
				lambda key=key, name=name: insert(
					{
						"doctype": "Price List",
						"price_list_name": name,
						"currency": currency,
						"selling": int(key in ("selling", "mrp")),
						"buying": int(key == "buying"),
						"enabled": 1,
					}
				),
			)
		run.cache.price_lists[key] = name


def setup_accounts(run):
	company = run.cache.company
	a = run.cache.accounts = frappe._dict()
	a.safe = ensure_account(
		run,
		"setup:account:safe",
		company,
		"Cash Safe (Demo)",
		["Cash In Hand"],
		{"account_type": "Cash", "is_group": 1},
		account_type="Cash",
	)
	a.over_short = ensure_account(
		run,
		"setup:account:over-short",
		company,
		"Cash Over and Short (Demo)",
		["Indirect Expenses"],
		{"root_type": "Expense", "is_group": 1},
	)
	a.gift_liability = ensure_account(
		run,
		"setup:account:gift-liability",
		company,
		"Gift Card Liability (Demo)",
		["Current Liabilities", "Duties and Taxes"],
		{"root_type": "Liability", "is_group": 1},
	)
	a.delivery_income = ensure_account(
		run,
		"setup:account:delivery-income",
		company,
		"Delivery Charges Income (Demo)",
		["Indirect Income"],
		{"root_type": "Income", "is_group": 1},
	)
	a.sales_tax = ensure_account(
		run,
		"setup:account:sales-tax",
		company,
		"Sales Tax Payable (Demo)",
		["Duties and Taxes"],
		{"root_type": "Liability", "is_group": 1},
		account_type="Tax",
		tax_rate=18,
	)
	a.shop_expenses = find_account(
		company, ["Miscellaneous Expenses", "Office Maintenance Expenses"]
	) or find_account(company, [], root_type="Expense", is_group=0)
	a.utility = (
		find_account(company, ["Utility Expenses", "Electricity", "Office Maintenance Expenses"])
		or a.shop_expenses
	)
	a.bank = ensure_account(
		run,
		"setup:account:bank",
		company,
		"G2 Demo Bank Current A/c",
		["Bank Accounts"],
		{"account_type": "Bank", "is_group": 1},
		account_type="Bank",
		account_currency=run.cache.currency,
	)

	bank = "G2 Demo Bank"
	if not frappe.db.exists("Bank", bank):
		run.ensure("setup:bank", lambda: insert({"doctype": "Bank", "bank_name": bank}))
	if a.bank:
		run.cache.bank_account = run.ensure(
			"setup:bank-account",
			lambda: insert(
				{
					"doctype": "Bank Account",
					"account_name": "G2 Demo Current",
					"bank": bank,
					"account": a.bank,
					"company": company,
					"is_company_account": 1,
					"bank_account_no": "0000-0000000001",
					"iban": None,
				}
			),
		)

	# Sales tax template (inclusive), used by the restaurant POS profile
	title = "G2 Demo GST 18% Inclusive"
	run.cache.tax_template = run.ensure(
		"setup:tax-template",
		lambda: (
			insert(
				{
					"doctype": "Sales Taxes and Charges Template",
					"title": title,
					"company": company,
					"taxes": [
						{
							"charge_type": "On Net Total",
							"account_head": a.sales_tax,
							"description": "GST 18% (demo)",
							"rate": 18,
							"included_in_print_rate": 1,
							"cost_center": run.cache.cost_center,
						}
					],
				}
			)
			if a.sales_tax
			else None
		),
	)


def ensure_mode_of_payment(run, name, mop_type, account):
	company = run.cache.company
	if not frappe.db.exists("Mode of Payment", name):
		run.ensure(
			f"setup:mode-of-payment:{name}",
			lambda: insert(
				{"doctype": "Mode of Payment", "mode_of_payment": name, "type": mop_type, "enabled": 1}
			),
		)
	if not frappe.db.exists("Mode of Payment", name) or not account:
		return None
	doc = frappe.get_doc("Mode of Payment", name)
	if not doc.enabled:
		doc.enabled = 1
	if not any(r.company == company for r in doc.accounts):
		doc.append("accounts", {"company": company, "default_account": account})
		doc.flags.ignore_permissions = True
		doc.save()
		frappe.db.commit()
	return name


def setup_payment_modes(run):
	a = run.cache.accounts
	bank = a.bank or run.cache.cash_account
	run.cache.mop = frappe._dict(
		cash=ensure_mode_of_payment(run, "Cash", "Cash", run.cache.cash_account),
		card=ensure_mode_of_payment(run, "Credit Card", "Bank", bank),
		jazzcash=ensure_mode_of_payment(run, "JazzCash", "Phone", bank),
		easypaisa=ensure_mode_of_payment(run, "Easypaisa", "Phone", bank),
		bank=ensure_mode_of_payment(run, "Bank Draft", "Bank", bank),
		gift=ensure_mode_of_payment(run, "Gift Card (Demo)", "General", a.gift_liability),
	)


def setup_users(run):
	run.cache.users = {}
	for key, (email, first_name, roles) in data.USERS.items():
		if not frappe.db.exists("User", email):
			run.ensure(
				f"setup:user:{key}",
				lambda email=email, first_name=first_name, roles=roles: insert(
					{
						"doctype": "User",
						"email": email,
						"first_name": first_name,
						"last_name": "(G2 Demo)",
						"enabled": 1,
						"send_welcome_email": 0,
						"user_type": "System User",
						"new_password": data.DEMO_PASSWORD,
						"roles": [{"role": r} for r in roles if frappe.db.exists("Role", r)],
					}
				),
			)
		run.cache.users[key] = email if frappe.db.exists("User", email) else "Administrator"


def setup_pos_settings(run):
	"""POS Awesome v16 needs POS Settings > Invoice Type = Sales Invoice."""
	meta = frappe.get_meta("POS Settings")
	if not meta.has_field("invoice_type"):
		return
	previous = frappe.db.get_single_value("POS Settings", "invoice_type")
	if "previous_pos_invoice_type" not in run.params:
		run.update_params(previous_pos_invoice_type=previous)
	if previous != "Sales Invoice":
		frappe.db.set_single_value("POS Settings", "invoice_type", "Sales Invoice")
		frappe.db.commit()


def run_all(run):
	run.log("Setting up the company, accounts, warehouses and price lists...")
	setup_company(run)
	setup_fiscal_years(run)
	setup_warehouses(run)
	setup_price_lists(run)
	setup_accounts(run)
	setup_payment_modes(run)
	setup_users(run)
	setup_pos_settings(run)
	run.log(f"Company: {run.cache.company}")
