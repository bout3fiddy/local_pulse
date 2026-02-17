resource "google_artifact_registry_repository" "this" {
  project       = var.project_id
  location      = var.region
  repository_id = var.repository_id
  description   = var.description
  format        = "DOCKER"

  cleanup_policies {
    id     = "keep-build-tags"
    action = "KEEP"

    condition {
      tag_prefixes = ["buildcache", "python-"]
      tag_state    = "TAGGED"
    }
  }

  cleanup_policies {
    id     = "keep-most-recent-10"
    action = "KEEP"

    most_recent_versions {
      keep_count = 10
    }
  }

  cleanup_policies {
    id     = "delete-untagged-older-than-3600s"
    action = "DELETE"

    condition {
      older_than = "3600s"
      tag_state  = "UNTAGGED"
    }
  }
}
