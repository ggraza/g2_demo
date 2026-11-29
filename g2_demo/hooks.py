app_name = "g2_demo"
app_title = "G2 Demo"
app_publisher = "G2Virtu"
app_description = "Removable demo and test data for ERPNext v16 and the G2Virtu POS Awesome fork"
app_email = "info@g2virtu.com"
app_license = "gpl-3.0"

# POS Awesome (G2Virtu fork, version-16 branch) provides the POS doctypes this app fills.
required_apps = ["erpnext", "posawesome"]

add_to_apps_screen = [
	{
		"name": "g2_demo",
		"logo": "/assets/g2_demo/images/g2-demo-logo.svg",
		"title": "G2 Demo",
		"route": "/desk/g2-demo-run",
		"has_permission": "g2_demo.api.has_app_permission",
	}
]
