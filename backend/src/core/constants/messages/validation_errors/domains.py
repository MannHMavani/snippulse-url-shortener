"""Validation error messages for custom domains module."""

MESSAGE_ERROR_DOMAIN_REQUIRED = "Domain name is required"
MESSAGE_ERROR_DOMAIN_INVALID = "Invalid domain name format"
MESSAGE_ERROR_DOMAIN_DISALLOWED = "This domain cannot be used as a custom domain"
MESSAGE_ERROR_DOMAIN_BLOCKED = "Domain is blocked by moderation policy"
MESSAGE_ERROR_DOMAIN_EXISTS = "This domain is already registered in your account"
MESSAGE_ERROR_DOMAIN_TAKEN = "This domain is already verified and claimed by another user"
MESSAGE_ERROR_DOMAIN_QUOTA_EXCEEDED = "Custom domain limit reached for this account"
MESSAGE_ERROR_DOMAIN_NOT_FOUND = "Custom domain not found"
MESSAGE_ERROR_DOMAIN_NOT_VERIFIED = "Custom domain is not verified"
MESSAGE_ERROR_DOMAIN_INACTIVE = "Custom domain is currently inactive"
MESSAGE_ERROR_DNS_VERIFICATION_FAILED = (
    "DNS verification failed. Ensure required TXT and CNAME records are configured"
)
MESSAGE_ERROR_FALLBACK_URL_INVALID = "Invalid fallback URL"
MESSAGE_ERROR_FALLBACK_URL_LOOP = "Fallback URL cannot point to the custom domain itself"
