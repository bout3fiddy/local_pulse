resource "google_artifact_registry_repository" "this" {
  project       = var.project_id
  location      = var.region
  repository_id = var.repository_id
  description   = var.description
  format        = "DOCKER"

  cleanup_policies {
    id     = "delete-older-than-7d"
    action = "DELETE"

    condition {
      older_than = "604800s"
      tag_state  = "ANY"
    }
  }

  cleanup_policies {
    id     = "keep-release-tags"
    action = "KEEP"

    condition {
      tag_prefixes = ["release-", "prod-"]
      tag_state    = "TAGGED"
    }
  }
}
