"""Validation and authorization error messages for admin and moderation endpoints."""

MESSAGE_ERROR_ADMIN_REQUIRED = "Administrator privileges are required for this action."
MESSAGE_ERROR_REPORT_NOT_FOUND = "Abuse report not found."
MESSAGE_ERROR_REPORT_ALREADY_RESOLVED = "This abuse report has already been reviewed."
MESSAGE_ERROR_DOMAIN_INVALID = "The provided domain name is invalid or cannot be blocked."
MESSAGE_ERROR_DOMAIN_ALREADY_BLOCKED = "This domain is already on the blocked list."
MESSAGE_ERROR_DOMAIN_NOT_FOUND = "Blocked domain entry not found."
MESSAGE_ERROR_SCAN_TARGET_REQUIRED = (
    "Either a URL or a valid report ID must be provided to run a safety scan."
)
