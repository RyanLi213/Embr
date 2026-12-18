# Secret Manager: a locked box for Neon's address, which contains the
# database password. Terraform only makes the box. The real address is added
# by hand in the console (Secret Manager > embr-database-url > New version),
# so it never appears in this repo, in Terraform's state or in chat.

resource "google_secret_manager_secret" "database_url" {
  secret_id = "embr-database-url"

  replication {
    auto {} # Google decides where to keep copies
  }

  depends_on = [google_project_service.apis]
}

# Cloud Run won't start while the box is empty, so the box starts with a
# placeholder. The real address, added later, becomes the "latest" version,
# which is the one Cloud Run reads.
resource "google_secret_manager_secret_version" "placeholder" {
  secret      = google_secret_manager_secret.database_url.id
  secret_data = "placeholder"

  lifecycle {
    # Adding the real address can switch the placeholder off; leave it off
    ignore_changes = [enabled]
  }
}

# Ask Embr's keys, one locked box each: Anthropic (Claude writes the answers),
# Voyage (turns questions into numbers for search) and Langfuse (numbers-only
# traces). Like Neon's box: Terraform makes each box with a placeholder, and
# the real key is added by hand as a new version (docs/deploy.md, "Ask Embr's
# keys"). Until then the chat answers "isn't answering right now" and tracing
# stays off. Nothing else breaks.
locals {
  ai_secrets = {
    anthropic = "embr-anthropic-api-key"
    voyage    = "embr-voyage-api-key"
    langfuse  = "embr-langfuse-secret-key"
  }
}

resource "google_secret_manager_secret" "ai" {
  for_each  = local.ai_secrets
  secret_id = each.value

  replication {
    auto {}
  }

  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "ai_placeholder" {
  for_each    = google_secret_manager_secret.ai
  secret      = each.value.id
  secret_data = "placeholder"

  lifecycle {
    ignore_changes = [enabled]
  }
}
