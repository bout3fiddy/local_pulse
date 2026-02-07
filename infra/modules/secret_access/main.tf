resource "google_secret_manager_secret_iam_member" "accessor" {
  for_each = var.secret_names

  project   = var.project_id
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = var.member
}
