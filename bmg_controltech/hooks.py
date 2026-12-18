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
# Only the new physical-hours reconciliation validate hook is registered.
# Existing source Server Scripts remain unchanged; duplicate validation is
# idempotent. Cloud jobs bypass validate and recompute reconciliation directly.
doc_events = {
    "Automatic Fleet Tracker": {
        "validate": "bmg_controltech.reconciliation.validate_document",
    },
}
