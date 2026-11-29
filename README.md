# G2 Demo: demo and test data for ERPNext v16 + POS Awesome

`g2_demo` is a Frappe app that fills an ERPNext v16 site with a realistic, removable demo
business and a full set of documents for testing the
[G2Virtu POS Awesome fork](https://github.com/ggraza/posawesome) (branch `version-16`).

The design follows [thava/erpnext_demo_gen](https://github.com/thava/erpnext_demo_gen):
every document the app creates is recorded in a registry (**G2 Demo Run** / **G2 Demo Record**),
a failed step is recorded and skipped instead of stopping the run, and one command removes
everything again.

The demo business is **G2 Demo Foods (Pvt) Ltd**, a fictional bakery, mini-mart and family
restaurant in Lahore that trades in PKR. All names, numbers and figures are made up.

## Requirements

- Frappe and ERPNext **version 16**, with the setup wizard completed.
- POS Awesome from `ggraza/posawesome` (`version-16`), installed and migrated
  (`bench --site <site> migrate`), so its custom fields and print formats exist.
- Redis running (`bench start` in development). Generating from the desk also needs a
  worker on the `long` queue.

Use a **test or demo site** rather than a live one: the demo creates its own company, but it
also sets *POS Settings > Invoice Type* to *Sales Invoice* (restored on removal) and adds demo
users, items and parties to the site.

## Install

```bash
bench get-app https://github.com/ggraza/g2_demo
bench --site demo.localhost install-app g2_demo
```

## Generate

```bash
bench --site demo.localhost g2-demo install            # 3 trading days, 8 sales per shift
bench --site demo.localhost g2-demo install --days 7 --sales-per-shift 12
bench --site demo.localhost g2-demo verify             # coverage of every POS Awesome doctype + ledger checks
bench --site demo.localhost g2-demo status
```

From the desk, open **G2 Demo** on the apps screen (or `/desk/g2-demo-run`) and click
**Generate Demo**.

| Option | Meaning |
| --- | --- |
| `--days` | Days of POS trading, ending today (default 3) |
| `--sales-per-shift` | POS sales per shift and POS Profile (default 8) |
| `--company` | Fill an existing company instead of creating *G2 Demo Foods (Pvt) Ltd* |
| `--seed` | Random seed, to repeat a demo exactly |
| `--close-today` | Close today's shifts too. By default they stay open so you can use the POS at once |
| `--resume G2-DEMO-00001` | Continue a run that stopped; finished steps are skipped |

A step that fails (for example because a site has different settings) is recorded with
its error and the rest still runs. The run then ends as *Completed with Errors*; `status`
and `verify` list the failed steps, and the **G2 Demo Run** form shows them under
*Failures*.

## Log in and test

| User | Password | Role |
| --- | --- | --- |
| `g2demo.cashier@example.com` | `G2demo@2026` | Cashier (owner of the shifts) |
| `g2demo.manager@example.com` | `G2demo@2026` | Manager, **POS manager PIN `4321`**, card `G2MGRCARD01` |
| `g2demo.waiter@example.com` | `G2demo@2026` | Waiter / captain on the restaurant profile |

Open `/app/rmsapp` (retail) or `/app/waiterapp` (waiter) and pick **G2 Demo Retail** or
**G2 Demo Restaurant**. Today's shifts are open; the retail shift has a held cart and the
restaurant has an open check on a table.

Useful test values: coupon `G2WELCOME`, referral code `G2-REF-FATIMA`, gift cards
`G2GC0001` (active, Rs 6,000), `G2GC0002` (blocked), store credit `G2SC0001`, RFID cards
`G2RFID0001`-`0003`, kiosk device `G2-KIOSK-01`, scale item barcodes `2100009`, `2100010`, `2100027`-`2100029` (EAN-13 scale
labels: prefix `21`, 7-digit item part, 5-digit weight in grams).

## What is generated

**ERPNext**: company (Pakistan, PKR, standard chart), fiscal year if missing, warehouses
(Retail Store, Bakery Counter, Restaurant Kitchen, Main Store), price lists (selling,
buying, MRP), bank, bank account and ledgers (safe, cash over/short, gift card liability,
delivery income, sales tax), inclusive GST 18% template, payment modes (Cash, Credit Card,
JazzCash, Easypaisa, Bank Draft, Gift Card), users, item groups, brands, 47 items (stock,
weighed, batch with expiry, made-to-order, services) with barcodes and prices, customer
groups, territory, customers with addresses and contacts, suppliers, employees, loyalty
program; Material Request → Purchase Order → Purchase Receipt → Purchase Invoice →
Payment Entry (paid, partly paid, unpaid); Stock Entry (transfer, material issue); Stock
Reconciliation; Quotation → Sales Order → Delivery Note → Sales Invoice → Payment Entry;
Sales Order → Sales Invoice → credit note.

**POS Awesome**, made through POS Awesome's own server API where there is one
(`update_invoice` / `submit_invoice`, `upload_offline_invoices`, `create_exchange`,
`make_closing_shift_from_opening`, `approve`, `log_void`, `no_sale`):

| Area | Documents |
| --- | --- |
| Shifts | Mode of Denomination (PKR notes and coins), POS Opening Shift, POS Closing Shift (with denominations, one cash short), Cash Counter Closing |
| Sales | POS sales paid by cash, cash with change, card, JazzCash, Easypaisa, split; weighed and batch items; coupon sale; delivery charges; delivery order (creates a Sales Order); credit sale; offline sale (POS Offline Invoice); return; item replacement (POS Item Exchange); held draft |
| Profiles | POS Profile *G2 Demo Retail* (supermarket features, offline, scale, exchange, delivery, themes, hotkeys, wallet QR) and *G2 Demo Restaurant* (fine dining, zones, tables, order types, KOT, captain) |
| Promotions | POS Offer (item group happy hours, buy-2-get-1, brand, grand total, coupon-based, referral, loyalty points, free chai), POS Coupon (promotional, gift card), Referral Code, POS Deal (mix and match, multi-buy, weekend), POS Markdown with labels, POS Gift Card (sold, top-up, blocked, store credit) |
| Supermarket | POS Manager PIN, POS Approval Log (approved and refused PIN), POS Void Log (line and cart voids), POS Void Reason, POS Drawer Log (no sale), POS Cash Movement (cash in, pickup, cash out with journal entries), POS Quick Key Page, POS Shelf Label Template and Queue, POS Kiosk Display and Device, POS Till Status |
| Restaurant | Service Zone, Service Table, Restaurant Floor, Order Type, Kitchen Production Unit, Kitchen Ticket and Queue Ticket (made by POS Awesome from the sales), POS Course, POS Modifier Group, POS Allergen, POS Reservation (booked, confirmed, waitlist, completed, no-show), POS Guest Feedback, Buffet Menu |
| Other | POS Expense Head and POS Expense Invoice (with journal entry), Delivery Charges, Food Quantity Sheet, Event Type, Shop Order, Gate Pass (in and out) and Gate Pass Type, Electricity Meter Number and Reading, IP Location, Employee Attendance, Commission Rule, Multi Barcode Labels, RFID Card, RMS Print Format, Item Group Head, Item Sub Group, Station |

Not generated on purpose: *Role Permissions Manager* (it changes the site's permissions),
the M-Pesa doctypes (they need real M-Pesa settings), *User Login Activity* and *POS Theme
Log* (filled by use). POS Themes are POS Awesome's own standard records.

## Remove

```bash
bench --site demo.localhost g2-demo uninstall
```

With the demo's own company, ERPNext's *Transaction Deletion Record* deletes the company's
transactions, then the registry removes the rest newest first and the company last. **This
also deletes transactions you added to the demo company yourself.** With `--company`, only
the documents in the registry are cancelled and deleted; your own documents in that company
stay. Records that cannot be removed (because something else links to them) are kept and
listed in the run's log; run `uninstall` again after removing what holds them.

`install-app` / `uninstall-app` install or remove the app; `g2-demo install` /
`g2-demo uninstall` generate or remove the data.

## License

GNU General Public License v3. The registry, resume and removal design is adapted from
[erpnext_demo_gen](https://github.com/thava/erpnext_demo_gen) by Thava Alagu (GPL-3.0).
