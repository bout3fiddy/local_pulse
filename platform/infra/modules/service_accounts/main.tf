resource "google_service_account" "this" {
  for_each = var.accounts

  project      = var.project_id
  account_id   = each.value.account_id
  display_name = each.value.display_name
}

locals {
  role_bindings = flatten([
    for key, account in var.accounts : [
      for role in account.project_roles : {
        binding_key = "${key}-${replace(role, "/", "_")}"
        account_key = key
        role        = role
      }
    ]
  ])
}

resource "google_project_iam_member" "project_roles" {
  for_each = {
    for binding in local.role_bindings : binding.binding_key => binding
  }

  project = var.project_id
  role    = each.value.role
  member  = "serviceAccount:${google_service_account.this[each.value.account_key].email}"
}
