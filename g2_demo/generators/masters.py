"""Items, prices, parties and employees."""

import frappe
from frappe.utils import add_days, flt

from g2_demo.config import data
from g2_demo.generators.utils import ean13, insert, start_date


def setup_item_groups_and_brands(run):
	for name, parent, is_group in data.ITEM_GROUPS:
		if not frappe.db.exists("Item Group", name):
			run.ensure(
				f"master:item-group:{name}",
				lambda name=name, parent=parent, is_group=is_group: insert(
					{
						"doctype": "Item Group",
						"item_group_name": name,
						"parent_item_group": parent
						or frappe.db.get_value(
							"Item Group", {"is_group": 1, "parent_item_group": ["in", ["", None]]}, "name"
						)
						or "All Item Groups",
						"is_group": is_group,
					}
				),
			)
	for brand in data.BRANDS:
		if not frappe.db.exists("Brand", brand):
			run.ensure(
				f"master:brand:{brand}", lambda brand=brand: insert({"doctype": "Brand", "brand": brand})
			)


def item_doc(run, row, idx):
	code, name, group, uom, selling, buying, wh_key, is_stock, brand = row
	doc = {
		"doctype": "Item",
		"item_code": code,
		"item_name": name,
		"description": name,
		"item_group": group,
		"stock_uom": uom,
		"is_stock_item": is_stock,
		"include_item_in_manufacturing": 0,
		"is_sales_item": 1,
		"is_purchase_item": int(bool(is_stock)),
		"valuation_rate": buying or 0,
		"brand": brand,
		"item_defaults": [
			{
				"company": run.cache.company,
				"default_warehouse": run.cache.warehouses[wh_key],
				"default_price_list": run.cache.price_lists["selling"],
			}
		],
		"barcodes": [],
	}
	if code in data.WEIGHED:
		doc["barcodes"].append({"barcode": f"21{idx:05d}", "uom": uom})
	else:
		doc["barcodes"].append({"barcode": ean13(f"8960001{idx:05d}"), "uom": uom})
	if code in data.BATCHED:
		doc.update(
			has_batch_no=1,
			create_new_batch=1,
			batch_number_series="G2YOG-.#####",
			has_expiry_date=1,
			shelf_life_in_days=10,
		)
	if code == "G2-RS-003":
		doc["posa_prep_minutes"] = 20
	return doc


def setup_items(run):
	run.cache.items = {}
	for idx, row in enumerate(data.ITEMS, 1):
		code = row[0]
		run.cache.items[code] = frappe._dict(
			code=code,
			name=row[1],
			group=row[2],
			uom=row[3],
			rate=row[4],
			buy=row[5],
			wh=row[6],
			stock=row[7],
			brand=row[8],
		)
		if frappe.db.exists("Item", code):
			continue

		def create(row=row, idx=idx):
			d = frappe.get_doc(item_doc(run, row, idx))
			d.flags.ignore_permissions = True
			d.flags.ignore_item_price_sync = True
			d.insert()
			return d

		run.ensure(f"master:item:{code}", create)


def setup_item_prices(run):
	pl = run.cache.price_lists
	for code, it in run.cache.items.items():
		if not frappe.db.exists("Item", code):
			continue
		rates = [("selling", it.rate)]
		if it.buy:
			rates.append(("buying", it.buy))
		if it.stock and it.group not in ("Fresh Produce",):
			rates.append(("mrp", round(it.rate * 1.08)))
		for key, rate in rates:
			if frappe.db.exists("Item Price", {"item_code": code, "price_list": pl[key]}):
				continue
			run.ensure(
				f"master:item-price:{key}:{code}",
				lambda code=code, key=key, rate=rate, it=it: insert(
					{
						"doctype": "Item Price",
						"item_code": code,
						"price_list": pl[key],
						"uom": it.uom,
						"price_list_rate": rate,
						"selling": int(key != "buying"),
						"buying": int(key == "buying"),
					}
				),
			)


def setup_parties(run):
	root_cg = frappe.db.get_value(
		"Customer Group", {"is_group": 1, "parent_customer_group": ["in", ["", None]]}, "name"
	)
	for cg in data.CUSTOMER_GROUPS:
		if not frappe.db.exists("Customer Group", cg):
			run.ensure(
				f"master:customer-group:{cg}",
				lambda cg=cg: insert(
					{
						"doctype": "Customer Group",
						"customer_group_name": cg,
						"parent_customer_group": root_cg,
						"is_group": 0,
					}
				),
			)
	root_t = frappe.db.get_value("Territory", {"is_group": 1, "parent_territory": ["in", ["", None]]}, "name")
	if not frappe.db.exists("Territory", data.TERRITORY):
		run.ensure(
			"master:territory",
			lambda: insert(
				{
					"doctype": "Territory",
					"territory_name": data.TERRITORY,
					"parent_territory": root_t,
					"is_group": 0,
				}
			),
		)

	run.cache.customers = []
	for i, (name, ctype, group, mobile, short) in enumerate(data.CUSTOMERS):
		run.cache.customers.append(name)
		if frappe.db.exists("Customer", name):
			continue
		doc = {
			"doctype": "Customer",
			"customer_name": name,
			"customer_type": ctype,
			"customer_group": group,
			"territory": data.TERRITORY,
			"mobile_no": mobile,
			"short_name": short,
			"default_currency": run.cache.currency,
		}
		if i == 2:
			doc["posa_discount"] = 5
		if i in (1, 3):
			doc["posa_birthday"] = f"1990-0{i}-1{i}"
		if i == 4:
			doc.update(posa_vip=1, posa_guest_preferences="Window table", posa_guest_allergies="Peanuts")
		run.ensure(f"master:customer:{name}", lambda doc=doc: insert(doc))

	for i, cust in enumerate(run.cache.customers[1:4], 1):
		run.ensure(
			f"master:address:{cust}",
			lambda cust=cust, i=i: (
				insert(
					{
						"doctype": "Address",
						"address_title": cust,
						"address_type": "Shipping",
						"address_line1": f"House {10 + i}, Block {chr(64 + i)}, Gulberg III",
						"city": "Lahore",
						"country": data.COUNTRY,
						"phone": f"0300000000{i + 1}",
						"is_primary_address": 1,
						"is_shipping_address": 1,
						"links": [{"link_doctype": "Customer", "link_name": cust}],
					}
				)
				if frappe.db.exists("Customer", cust)
				else None
			),
		)

	root_sg = frappe.db.get_value(
		"Supplier Group", {"is_group": 1, "parent_supplier_group": ["in", ["", None]]}, "name"
	)
	if not frappe.db.exists("Supplier Group", data.SUPPLIER_GROUP):
		run.ensure(
			"master:supplier-group",
			lambda: insert(
				{
					"doctype": "Supplier Group",
					"supplier_group_name": data.SUPPLIER_GROUP,
					"parent_supplier_group": root_sg,
				}
			),
		)
	run.cache.suppliers = {}
	for name, groups in data.SUPPLIERS:
		run.cache.suppliers[name] = groups
		if frappe.db.exists("Supplier", name):
			continue
		run.ensure(
			f"master:supplier:{name}",
			lambda name=name: insert(
				{
					"doctype": "Supplier",
					"supplier_name": name,
					"supplier_group": data.SUPPLIER_GROUP,
					"supplier_type": "Company",
					"country": data.COUNTRY,
					"default_currency": run.cache.currency,
				}
			),
		)


def setup_employees(run):
	run.cache.employees = []
	for first, last, gender, dob in data.EMPLOYEES:
		name = run.ensure(
			f"master:employee:{first}",
			lambda first=first, last=last, gender=gender, dob=dob: insert(
				{
					"doctype": "Employee",
					"first_name": first,
					"last_name": f"{last} (Demo)",
					"gender": gender if frappe.db.exists("Gender", gender) else None,
					"date_of_birth": dob,
					"date_of_joining": add_days(start_date(run), -400),
					"company": run.cache.company,
					"status": "Active",
				}
			),
		)
		if name:
			run.cache.employees.append(name)


def run_all(run):
	run.log("Creating item groups, items, prices, customers, suppliers and employees...")
	setup_item_groups_and_brands(run)
	setup_items(run)
	setup_item_prices(run)
	setup_parties(run)
	setup_employees(run)
