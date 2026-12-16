app_name = "bmg_controltech"
app_title = "BMG Controltech"
app_publisher = "Controltech Integration Contributors"
app_description = "Conservative cloud-native telematics ingestion"
app_email = "maintainers@example.invalid"
app_license = "MIT"
required_apps = ["erpnext"]
after_install = "bmg_controltech.setup.bootstrap"
after_migrate = "bmg_controltech.setup.bootstrap"
scheduler_events = {"cron": {
    "*/5 * * * *": ["bmg_controltech.jobs.enqueue_locations"],
    "0 * * * *": ["bmg_controltech.jobs.enqueue_activity"],
}}
# Deliberately no doc_events: existing source Server Scripts remain unchanged.
