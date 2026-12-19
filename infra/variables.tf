# Our settings, in one place. Other files use them as var.<name>.
# None of these are secret, except alert_email and ncbi_email, which are private.

variable "project_id" {
  description = "The Google Cloud project that holds everything for Embr"
  type        = string
  default     = "grand-magpie-515906-i0"
}

variable "region" {
  description = "N. Virginia: the same area as Neon's database (AWS US East 1), so the API reaches it quickly"
  type        = string
  default     = "us-east4"
}

variable "github_repo" {
  description = "The only GitHub repo allowed to deploy the API"
  type        = string
  default     = "RyanLi213/Embr"
}

variable "clerk_issuer" {
  description = "Clerk's public address; the API uses it to check sign-in tokens"
  type        = string
  default     = "https://positive-dane-4610.clerk.accounts.dev"
}

variable "cors_origins" {
  description = "Websites allowed to call the API from a browser"
  type        = list(string)
  default     = ["https://embr-lovat.vercel.app"]
}

variable "alert_email" {
  description = "Where uptime alerts are emailed. Private, so it has no default: it's set in infra/terraform.tfvars, which git ignores (copy terraform.tfvars.example)"
  type        = string
  sensitive   = true
}

variable "langfuse_project_id" {
  description = "Langfuse's ID for Embr's project (not secret). Empty keeps Ask Embr's traces off"
  type        = string
  default     = ""
  sensitive   = true
}

variable "collect_schedule" {
  description = "When the daily news job runs, in cron's format, Toronto time: every day at 6 in the morning"
  type        = string
  default     = "0 6 * * *"
}

variable "ncbi_email" {
  description = "Contact email the daily news job sends to PubMed's search API; private, so set only in terraform.tfvars. Blank means none is sent"
  type        = string
  default     = ""
  sensitive   = true
}

variable "news_agent" {
  description = "Whether the agent version of the daily news job (step 3) runs after the fixed job each morning: \"on\" or \"off\". Costs up to $0.30 a run when on"
  type        = string
  default     = "off"

  validation {
    condition     = contains(["on", "off"], var.news_agent)
    error_message = "news_agent must be \"on\" or \"off\"."
  }
}
