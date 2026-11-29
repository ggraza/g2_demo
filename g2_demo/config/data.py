"""The demo business: a Lahore bakery, mini-mart and family restaurant.

All names, phone numbers, NTNs and figures are made up. Prices are in PKR.
"""

COMPANY_NAME = "G2 Demo Foods (Pvt) Ltd"
COMPANY_ABBR = "G2D"
COUNTRY = "Pakistan"
CURRENCY = "PKR"
DEMO_LABEL = "Fictional company created by the g2_demo app. All names, numbers and figures are imaginary."

# warehouse key -> name (without the company abbreviation)
WAREHOUSES = {
	"retail": "Retail Store",
	"bakery": "Bakery Counter",
	"kitchen": "Restaurant Kitchen",
	"main": "Main Store",
}

PRICE_LISTS = {
	"selling": "G2 Demo Selling",
	"buying": "G2 Demo Buying",
	"mrp": "G2 Demo MRP",
}

ITEM_GROUPS = [
	# name, parent (None = All Item Groups)
	("G2 Demo Products", None, 1),
	("Bakery", "G2 Demo Products", 0),
	("Sweets", "G2 Demo Products", 0),
	("Grocery", "G2 Demo Products", 0),
	("Dairy", "G2 Demo Products", 0),
	("Beverages", "G2 Demo Products", 0),
	("Fresh Produce", "G2 Demo Products", 0),
	("Restaurant Starters", "G2 Demo Products", 0),
	("Restaurant Mains", "G2 Demo Products", 0),
	("Restaurant Bread", "G2 Demo Products", 0),
	("Restaurant Drinks", "G2 Demo Products", 0),
	("Restaurant Desserts", "G2 Demo Products", 0),
	("Services", "G2 Demo Products", 0),
]

BRANDS = ["G2 Fresh", "Dairy Gold", "Spice Kingdom", "Crisp Valley", "Blue Spring"]

# code, name, group, uom, selling, buying, warehouse key, is_stock, brand
ITEMS = [
	# bakery
	("G2-BK-001", "Chicken Patty", "Bakery", "Nos", 120, 70, "bakery", 1, "G2 Fresh"),
	("G2-BK-002", "Chocolate Fudge Cake 2 lb", "Bakery", "Nos", 2200, 1350, "bakery", 1, "G2 Fresh"),
	("G2-BK-003", "Fresh Cream Cake 2 lb", "Bakery", "Nos", 1800, 1100, "bakery", 1, "G2 Fresh"),
	("G2-BK-004", "Milky Bread Large", "Bakery", "Nos", 220, 150, "bakery", 1, "G2 Fresh"),
	("G2-BK-005", "Butter Croissant", "Bakery", "Nos", 180, 95, "bakery", 1, "G2 Fresh"),
	("G2-BK-006", "Cake Rusk Pack", "Bakery", "Nos", 350, 210, "bakery", 1, "G2 Fresh"),
	("G2-BK-007", "Chicken Pizza Slice", "Bakery", "Nos", 350, 190, "bakery", 1, "G2 Fresh"),
	("G2-BK-008", "Coconut Cookies Box", "Bakery", "Nos", 650, 390, "bakery", 1, "G2 Fresh"),
	# sweets, sold by weight
	("G2-SW-001", "Assorted Mithai", "Sweets", "Kg", 1600, 950, "bakery", 1, "G2 Fresh"),
	("G2-SW-002", "Gulab Jamun", "Sweets", "Kg", 1400, 820, "bakery", 1, "G2 Fresh"),
	# grocery
	("G2-GR-001", "Basmati Rice 5 kg", "Grocery", "Nos", 2400, 1950, "retail", 1, "Spice Kingdom"),
	("G2-GR-002", "Cooking Oil 1 L", "Grocery", "Nos", 620, 540, "retail", 1, "Crisp Valley"),
	("G2-GR-003", "White Sugar 1 kg", "Grocery", "Nos", 160, 140, "retail", 1, "Crisp Valley"),
	("G2-GR-004", "Black Tea 475 g", "Grocery", "Nos", 1150, 960, "retail", 1, "Spice Kingdom"),
	("G2-GR-005", "Tomato Ketchup 800 g", "Grocery", "Nos", 480, 390, "retail", 1, "Spice Kingdom"),
	("G2-GR-006", "Family Biscuits Pack", "Grocery", "Nos", 300, 245, "retail", 1, "Crisp Valley"),
	("G2-GR-007", "Biryani Masala", "Grocery", "Nos", 140, 105, "retail", 1, "Spice Kingdom"),
	# dairy
	("G2-DY-001", "Fresh Milk 1 L", "Dairy", "Nos", 230, 200, "retail", 1, "Dairy Gold"),
	("G2-DY-002", "Plain Yogurt 1 kg", "Dairy", "Nos", 280, 235, "retail", 1, "Dairy Gold"),
	("G2-DY-003", "Salted Butter 200 g", "Dairy", "Nos", 520, 440, "retail", 1, "Dairy Gold"),
	("G2-DY-004", "Cheese Slices 200 g", "Dairy", "Nos", 650, 540, "retail", 1, "Dairy Gold"),
	# beverages
	("G2-BV-001", "Mineral Water 1.5 L", "Beverages", "Nos", 110, 80, "retail", 1, "Blue Spring"),
	("G2-BV-002", "Cola 1.5 L", "Beverages", "Nos", 220, 175, "retail", 1, "Blue Spring"),
	("G2-BV-003", "Mango Juice 1 L", "Beverages", "Nos", 360, 290, "retail", 1, "Blue Spring"),
	("G2-BV-004", "Orange Juice 1 L", "Beverages", "Nos", 360, 290, "retail", 1, "Blue Spring"),
	("G2-BV-005", "Apple Juice 1 L", "Beverages", "Nos", 380, 300, "retail", 1, "Blue Spring"),
	# fresh produce, weighed
	("G2-FP-001", "Tomatoes", "Fresh Produce", "Kg", 180, 130, "retail", 1, None),
	("G2-FP-002", "Potatoes", "Fresh Produce", "Kg", 120, 85, "retail", 1, None),
	("G2-FP-003", "Onions", "Fresh Produce", "Kg", 140, 100, "retail", 1, None),
	("G2-FP-004", "Bananas (Dozen)", "Fresh Produce", "Nos", 240, 180, "retail", 1, None),
	# restaurant (made to order, not stocked)
	("G2-RS-001", "Chicken Corn Soup", "Restaurant Starters", "Nos", 450, 0, "kitchen", 0, None),
	("G2-RS-002", "Seekh Kebab (4 pcs)", "Restaurant Starters", "Nos", 800, 0, "kitchen", 0, None),
	("G2-RS-003", "Chicken Karahi Half", "Restaurant Mains", "Nos", 1800, 0, "kitchen", 0, None),
	("G2-RS-004", "Mutton Karahi Half", "Restaurant Mains", "Nos", 2900, 0, "kitchen", 0, None),
	("G2-RS-005", "Chicken Biryani", "Restaurant Mains", "Nos", 650, 0, "kitchen", 0, None),
	("G2-RS-006", "Zinger Burger", "Restaurant Mains", "Nos", 690, 0, "kitchen", 0, None),
	("G2-RS-007", "Club Sandwich", "Restaurant Mains", "Nos", 750, 0, "kitchen", 0, None),
	("G2-RS-008", "Roghni Naan", "Restaurant Bread", "Nos", 80, 0, "kitchen", 0, None),
	("G2-RS-009", "Tandoori Roti", "Restaurant Bread", "Nos", 40, 0, "kitchen", 0, None),
	("G2-RS-010", "Fresh Lime", "Restaurant Drinks", "Nos", 250, 0, "kitchen", 0, None),
	("G2-RS-011", "Doodh Patti Chai", "Restaurant Drinks", "Nos", 120, 0, "kitchen", 0, None),
	("G2-RS-012", "Soft Drink Can", "Restaurant Drinks", "Nos", 150, 0, "kitchen", 0, None),
	("G2-RS-013", "Kheer", "Restaurant Desserts", "Nos", 300, 0, "kitchen", 0, None),
	("G2-RS-014", "Gajar Halwa", "Restaurant Desserts", "Nos", 380, 0, "kitchen", 0, None),
	# services
	("G2-SV-001", "Hi-Tea Buffet (Per Head)", "Services", "Nos", 3500, 0, "kitchen", 0, None),
	("G2-SV-002", "Gift Card", "Services", "Nos", 1, 0, "retail", 0, None),
	("G2-SV-003", "Home Delivery Charge", "Services", "Nos", 150, 0, "retail", 0, None),
]

WEIGHED = {"G2-SW-001", "G2-SW-002", "G2-FP-001", "G2-FP-002", "G2-FP-003"}
BATCHED = {"G2-DY-002"}  # yogurt carries batches with expiry (markdown / GS1 tests)

CUSTOMER_GROUPS = ["G2 Walk-In", "G2 Regular", "G2 Corporate"]
TERRITORY = "Lahore (G2 Demo)"

# name, type, group, mobile, short name
CUSTOMERS = [
	("G2 Walk-In Customer", "Individual", "G2 Walk-In", "03000000001", "Walk-In"),
	("Ahmed Raza (Demo)", "Individual", "G2 Regular", "03000000002", "Ahmed"),
	("Fatima Noor (Demo)", "Individual", "G2 Regular", "03000000003", "Fatima"),
	("Bilal Khan (Demo)", "Individual", "G2 Regular", "03000000004", "Bilal"),
	("Ayesha Siddiqui (Demo)", "Individual", "G2 Regular", "03000000005", "Ayesha"),
	("Usman Tariq (Demo)", "Individual", "G2 Regular", "03000000006", "Usman"),
	("Hina Javed (Demo)", "Individual", "G2 Regular", "03000000007", "Hina"),
	("Zain Malik (Demo)", "Individual", "G2 Regular", "03000000008", "Zain"),
	("Sana Iqbal (Demo)", "Individual", "G2 Regular", "03000000009", "Sana"),
	("Gulberg Catering Services (Demo)", "Company", "G2 Corporate", "03000000010", "Gulberg Catering"),
	("Model Town Events (Demo)", "Company", "G2 Corporate", "03000000011", "MT Events"),
	("Al-Noor Mart (Demo)", "Company", "G2 Corporate", "03000000012", "Al-Noor"),
]
WALK_IN = CUSTOMERS[0][0]

SUPPLIER_GROUP = "G2 Demo Suppliers"
# name, item groups supplied
SUPPLIERS = [
	("Lahore Flour & Bakery Supplies (Demo)", ["Bakery", "Sweets"]),
	("Punjab Dairy Distributors (Demo)", ["Dairy"]),
	("City Beverages Distributor (Demo)", ["Beverages"]),
	("Green Valley Vegetables (Demo)", ["Fresh Produce"]),
	("Metro Grocery Wholesale (Demo)", ["Grocery"]),
]

# Pakistani rupee notes and coins: name, value, type. POS Awesome reads the value
# from the name (mode_of_denomination * qty), so the names are the plain numbers.
DENOMINATIONS = [
	("5000", 5000, "Banknotes"),
	("1000", 1000, "Banknotes"),
	("500", 500, "Banknotes"),
	("100", 100, "Banknotes"),
	("50", 50, "Banknotes"),
	("20", 20, "Banknotes"),
	("10", 10, "Banknotes"),
	("5", 5, "Coins"),
	("2", 2, "Coins"),
	("1", 1, "Coins"),
]

# Demo users: email, first name, roles
USERS = {
	"cashier": ("g2demo.cashier@example.com", "Demo Cashier", ["Sales User", "Accounts User", "Stock User"]),
	"manager": (
		"g2demo.manager@example.com",
		"Demo Manager",
		["Sales Manager", "Accounts Manager", "Stock Manager", "Sales User", "Accounts User", "Stock User"],
	),
	"waiter": ("g2demo.waiter@example.com", "Demo Waiter", ["Sales User"]),
}
MANAGER_PIN = "4321"
DEMO_PASSWORD = "G2demo@2026"

EMPLOYEES = [("Imran", "Shah", "Male", "1990-04-12"), ("Rabia", "Akram", "Female", "1994-09-03")]
