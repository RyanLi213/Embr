# Turns on the Google services we use. Every service starts switched off in a
# new project ("Google APIs" here means these on/off switches, not our API).

resource "google_project_service" "apis" {
  for_each = toset([
    "artifactregistry.googleapis.com",     # stores the API's Docker images
    "cloudresourcemanager.googleapis.com", # lets Terraform give out permissions
    "cloudscheduler.googleapis.com",       # starts the daily news job every morning
    "iam.googleapis.com",                  # identities for the API and for GitHub Actions
    "iamcredentials.googleapis.com",       # short-lived logins for GitHub Actions
    "monitoring.googleapis.com",           # the uptime check and its email alert
    "run.googleapis.com",                  # runs the API and the daily news job
    "secretmanager.googleapis.com",        # holds Neon's address
    "sts.googleapis.com",                  # swaps GitHub's token for a Google one
  ])

  service = each.value

  # If this file is ever removed, leave the services on: switching one off
  # can break whatever still uses it
  disable_on_destroy = false
}
