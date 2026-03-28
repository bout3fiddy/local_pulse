# Vulture whitelist -- suppress false positives for stub function parameters
# retained for call-site compatibility after the GCP-to-Railway migration,
# and other known false positives.


# auth.get_gcp_identity_token stub (src/local_pulse/shared/auth.py)
required_in_cloud_run  # noqa: B018, F821

# draft_service.py kwargs (services/public-runtime/services/draft_service.py)
kwargs  # noqa: B018, F821
