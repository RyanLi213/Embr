# The daily "what's new" job: a Cloud Run job (it runs to the end, then stops,
# unlike the API, which waits for requests). Cloud Scheduler starts it every
# morning; it searches the trusted sites, reads what's new and saves it for the
# "New for you" cards. Code: apps/api/src/embr_api/news/collect.py.
#
# Cost: Claude's searches and reading stop themselves past 50 cents a run
# (about $5 a month, usually less). The job itself runs a few minutes a day,
# inside Cloud Run's free tier. The scheduler is free (3 jobs a month are) and
# the failure alert is about $0.10 a month.

# The job's own identity: it may read Neon's address and Anthropic's key, and
# nothing else (not Voyage's or Langfuse's keys, which it doesn't use)
resource "google_service_account" "collect" {
  account_id   = "embr-collect"
  display_name = "Embr daily news job (runs on Cloud Run)"

  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "collect_reads_database_url" {
  secret_id = google_secret_manager_secret.database_url.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.collect.member
}

resource "google_secret_manager_secret_iam_member" "collect_reads_anthropic_key" {
  secret_id = google_secret_manager_secret.ai["anthropic"].id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.collect.member
}

resource "google_cloud_run_v2_job" "collect" {
  name     = "embr-collect"
  location = var.region

  template {
    task_count = 1

    template {
      service_account = google_service_account.collect.email
      timeout         = "1800s" # 30 minutes; a normal run takes a few
      max_retries     = 1       # a failed run is tried once more, then the alert emails

      containers {
        # Starts on the same image the API runs now (the API's own image is set
        # by the deploy workflow, and Terraform reads it back), so the job works
        # from the first morning. After that the deploy workflow updates it
        # with each new image, and Terraform leaves it alone (see lifecycle).
        image   = google_cloud_run_v2_service.api.template[0].containers[0].image
        command = ["python", "-m", "embr_api.news.collect"]

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }

        # The job's settings (see apps/api/src/embr_api/core/config.py)
        env {
          name  = "EMBR_ENVIRONMENT"
          value = "production"
        }
        env {
          name  = "EMBR_NCBI_EMAIL"
          value = var.ncbi_email
        }
        env {
          name  = "EMBR_NEWS_AGENT"
          value = var.news_agent
        }
        env {
          name = "EMBR_DATABASE_URL"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.database_url.secret_id
              version = "latest"
            }
          }
        }
        env {
          name = "EMBR_ANTHROPIC_API_KEY"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.ai["anthropic"].secret_id
              version = "latest"
            }
          }
        }
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].template[0].containers[0].image, # set by the deploy workflow
      client,                                      # which tool last deployed
      client_version,
    ]
  }

  depends_on = [
    google_project_service.apis,
    google_secret_manager_secret_iam_member.collect_reads_database_url,
    google_secret_manager_secret_iam_member.collect_reads_anthropic_key,
  ]
}

# The identity Cloud Scheduler starts the job as. It may run this one job, and
# nothing else
resource "google_service_account" "scheduler" {
  account_id   = "embr-scheduler"
  display_name = "Starts Embr's daily news job"

  depends_on = [google_project_service.apis]
}

resource "google_cloud_run_v2_job_iam_member" "scheduler_runs_collect" {
  name     = google_cloud_run_v2_job.collect.name
  location = google_cloud_run_v2_job.collect.location
  role     = "roles/run.invoker"
  member   = google_service_account.scheduler.member
}

resource "google_cloud_scheduler_job" "collect" {
  name        = "embr-collect-daily"
  description = "Starts the daily news job (infra/collect.tf)"
  region      = var.region
  schedule    = var.collect_schedule
  time_zone   = "America/Toronto"

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/${google_cloud_run_v2_job.collect.id}:run"

    oauth_token {
      service_account_email = google_service_account.scheduler.email
    }
  }

  depends_on = [
    google_project_service.apis,
    google_cloud_run_v2_job_iam_member.scheduler_runs_collect,
  ]
}

# Emails Ryan when a run fails (after its one retry): no topic could be
# searched, or the database didn't answer. A run that only skipped some pages
# still counts as working; its notes are in the collection_runs table.
resource "google_monitoring_alert_policy" "collect_failed" {
  display_name = "Embr's daily news job failed"
  combiner     = "OR"

  conditions {
    display_name = "A run of embr-collect failed"

    condition_threshold {
      filter          = "metric.type=\"run.googleapis.com/job/completed_execution_count\" AND resource.type=\"cloud_run_job\" AND resource.label.job_name=\"${google_cloud_run_v2_job.collect.name}\" AND metric.label.result=\"failed\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"

      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_DELTA"
        cross_series_reducer = "REDUCE_SUM"
      }

      trigger {
        count = 1
      }
    }
  }

  notification_channels = [google_monitoring_notification_channel.email.id]

  alert_strategy {
    notification_prompts = ["OPENED"]
    auto_close           = "86400s" # closes itself after a day, ready for the next failure
  }

  documentation {
    mime_type = "text/markdown"
    content   = <<-EOT
      Embr's daily news job (embr-collect) failed. See docs/deploy.md (The daily news
      job) for its logs and how to run it again by hand. The chat still works; the
      "New for you" cards just show older items until the next good run.
    EOT
  }
}
