# Uptime check and alert: Google calls the API's /v1/health/ready every 15
# minutes from 3 places in the US, and emails Ryan when it fails, and again
# when it's working again.
#
# Why every 15 minutes and not more often: each check wakes Neon's database,
# which then stays awake for 5 minutes. Every 15 minutes keeps it awake about a
# third of the time (roughly 60 of Neon's 100 free compute-hours a month);
# every 5 minutes would keep it awake all month and go over, and Neon would
# suspend the database until the next month.
#
# Cost: the checks are free (1 million a month are; this is about 8,600). The
# alert rule costs about $0.10 US a month, plus a little for the data it reads.

locals {
  # The API's address without "https://": the uptime check wants the host on its own
  api_host = trimprefix(google_cloud_run_v2_service.api.uri, "https://")
}

resource "google_monitoring_uptime_check_config" "api_ready" {
  display_name = "Embr API is ready"
  period       = "900s" # every 15 minutes (see above)
  # A waking API and database can take several seconds, so allow up to 30
  timeout = "30s"
  # Google's minimum is 3 places; these are all in the US, near the API
  selected_regions = ["USA_VIRGINIA", "USA_IOWA", "USA_OREGON"]

  http_check {
    path         = "/v1/health/ready"
    port         = 443
    use_ssl      = true
    validate_ssl = true
    # /ready answers 503 when the database is down, which counts as a failure
    accepted_response_status_codes {
      status_class = "STATUS_CLASS_2XX"
    }
  }

  monitored_resource {
    type = "uptime_url"
    labels = {
      project_id = var.project_id
      host       = local.api_host
    }
  }

  depends_on = [google_project_service.apis]
}

# Where alerts go. The address comes from infra/terraform.tfvars, which git
# ignores, so it stays out of the public repo.
resource "google_monitoring_notification_channel" "email" {
  display_name = "Email Ryan"
  type         = "email"
  labels = {
    email_address = var.alert_email
  }

  depends_on = [google_project_service.apis]
}

resource "google_monitoring_alert_policy" "api_not_ready" {
  display_name = "Embr API is not ready"
  combiner     = "OR"

  conditions {
    display_name = "The ready check fails from more than one place"

    # Google's standard rule for uptime checks: count the places whose latest
    # check failed, and alert when it's more than one. One place failing alone
    # is usually that place's own network, not Embr.
    condition_threshold {
      filter          = "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\" AND resource.type=\"uptime_url\" AND metric.label.check_id=\"${google_monitoring_uptime_check_config.api_ready.uptime_check_id}\""
      comparison      = "COMPARISON_GT"
      threshold_value = 1
      duration        = "0s"

      aggregations {
        alignment_period     = "1800s" # long enough to always hold each place's latest check
        per_series_aligner   = "ALIGN_NEXT_OLDER"
        cross_series_reducer = "REDUCE_COUNT_FALSE"
        group_by_fields      = ["resource.label.*"]
      }

      trigger {
        count = 1
      }
    }
  }

  notification_channels = [google_monitoring_notification_channel.email.id]

  alert_strategy {
    # One email when it breaks, and one when it's working again
    notification_prompts = ["OPENED", "CLOSED"]
  }

  documentation {
    mime_type = "text/markdown"
    content   = <<-EOT
      Embr's API isn't ready: https://${local.api_host}/v1/health/ready doesn't answer 200.
      It answers 503 when Neon's database is down. See docs/deploy.md (Uptime alerts)
      for what to check: the Cloud Run logs, Neon's status, and the latest deploy.
    EOT
  }
}
