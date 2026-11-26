"""Link validation error messages."""

MESSAGE_ERROR_URL_INVALID = "Please provide a valid http or https URL."
MESSAGE_ERROR_URL_TOO_LONG = "URL must not exceed 2048 characters."
MESSAGE_ERROR_URL_CREDENTIALS = "URLs containing embedded credentials are not permitted."
MESSAGE_ERROR_URL_UNSAFE_HOST = "Destination host is private, internal, or unreachable."
MESSAGE_ERROR_URL_SELF_LOOP = "Shortening URLs pointing to this service is not allowed."
MESSAGE_ERROR_URL_BLOCKED_SAFETY = (
    "Destination URL was flagged as unsafe or malicious and cannot be shortened."
)
MESSAGE_ERROR_ALIAS_AUTH_REQUIRED = "Sign in to create links with a custom alias."
MESSAGE_ERROR_ALIAS_FORMAT = (
    "Custom alias must be 3-50 lowercase letters, numbers, or hyphens, "
    "starting and ending with an alphanumeric character."
)
MESSAGE_ERROR_ALIAS_RESERVED = "This custom alias is reserved and cannot be used."
MESSAGE_ERROR_ALIAS_TAKEN = "This custom alias is already in use."
MESSAGE_ERROR_LINK_NOT_FOUND = "Short link was not found."
MESSAGE_ERROR_LINK_PAUSED = "This short link has been paused by its owner."
MESSAGE_ERROR_LINK_SCHEDULED = "This short link is scheduled and not yet active."
MESSAGE_ERROR_LINK_EXPIRED = "This short link has expired."
MESSAGE_ERROR_LINK_LIMIT_REACHED = "This short link has reached its maximum click limit."
MESSAGE_ERROR_EXPIRATION_PAST = "Expiration timestamp must be in the future."
MESSAGE_ERROR_SCHEDULE_INVALID = "Expiration timestamp must be after the scheduled start time."
MESSAGE_ERROR_TURNSTILE_FAILED = "Bot verification failed. Please retry."
MESSAGE_ERROR_QR_FORMAT = "QR format must be either 'png' or 'svg'."
MESSAGE_ERROR_QR_COLOR = "QR colors must be valid 6-digit hex codes (e.g. #0F172A)."
MESSAGE_ERROR_CLAIM_INVALID = "No matching unclaimed links matched the provided claim tokens."
