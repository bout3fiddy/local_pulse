output "granted_secrets" {
  description = "Secrets that received accessor grant."
  value       = toset([for _, binding in google_secret_manager_secret_iam_member.accessor : binding.secret_id])
}
