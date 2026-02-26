output "emails" {
  description = "Service account emails keyed by logical name."
  value = {
    for key, account in google_service_account.this : key => account.email
  }
}

output "names" {
  description = "Service account fully-qualified resource names keyed by logical name."
  value = {
    for key, account in google_service_account.this : key => account.name
  }
}
