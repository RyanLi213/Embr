# Uptime check and alert: Google calls the API's /v1/health/live every 15
# minutes from 3 places in the US (so about every 5 minutes in all), and emails
# Ryan when it fails, and again when it's working again.
#
# Why /live and not /ready: /ready asks Neon's database, and every question
# keeps Neon awake for 5 more minutes. With a call about every 5 minutes, Neon
# almost never slept and used all 100 of its free compute-hours by 18 December
# 2026, after which Neon switches the database off until the next month. /live
# never touches the database. The database is still checked by every deploy
# (it calls /ready) and once a day by the daily news job (its own alert in
# collect.tf emails when a run fails).
#
# Cost: the checks are free (1 million a month are; this is about 8,600). The
# alert rule costs about $0.10 US a month, plus a little for the data it reads.

locals {
  # The API's address without "https://": the uptime check wants the host on its own
  api_host = trimprefix(google_cloud_run_v2_service.api.uri, "https://")
}

resource "google_monitoring_uptime_check_config" "api_live" {
  display_name = "Embr API is running"
  period       = "900s" # every 15 minutes from each place (see above)
  # A waking API can take several seconds, so allow up to 30
  timeout = "30s"
  # Google's minimum is 3 places; these are all in the US, near the API
  selected_regions = ["USA_VIRGINIA", "USA_IOWA", "USA_OREGON"]

  http_check {
    path         = "/v1/health/live"
    port         = 443
    use_ssl      = true
    validate_ssl = true
    # /live answers 200 whenever the API is running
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

resource "google_monitoring_alert_policy" "api_down" {
  display_name = "Embr API is down"
  combiner     = "OR"

  conditions {
    display_name = "The check fails from more than one place"

    # Google's standard rule for uptime checks: count the places whose latest
    # check failed, and alert when it's more than one. One place failing alone
    # is usually that place's own network, not Embr.
    condition_threshold {
      filter          = "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\" AND resource.type=\"uptime_url\" AND metric.label.check_id=\"${google_monitoring_uptime_check_config.api_live.uptime_check_id}\""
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
      Embr's API isn't answering: https://${local.api_host}/v1/health/live doesn't answer 200.
      See docs/deploy.md (Uptime alerts) for what to check: the Cloud Run logs and the
      latest deploy.
    EOT
  }
}

# The check and alert were renamed when the check moved from /ready to /live.
# These tell Terraform they're the same things, so it changes them in place
# instead of deleting and remaking them.
moved {
  from = google_monitoring_uptime_check_config.api_ready
  to   = google_monitoring_uptime_check_config.api_live
}

moved {
  from = google_monitoring_alert_policy.api_not_ready
  to   = google_monitoring_alert_policy.api_down
}
