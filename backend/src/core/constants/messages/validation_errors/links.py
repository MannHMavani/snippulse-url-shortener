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
MESSAGE_ERROR_PASSWORD_AUTH_REQUIRED = "Sign in to protect links with a passphrase."
MESSAGE_ERROR_ONE_TIME_AUTH_REQUIRED = "Sign in to create one-time self-destruct links."
MESSAGE_ERROR_OG_AUTH_REQUIRED = "Sign in to configure custom social media previews."
MESSAGE_ERROR_LINK_PASSWORD_LENGTH = "Passphrase must be between 4 and 128 characters."
MESSAGE_ERROR_LINK_PASSWORD_REQUIRED = "Passphrase is required to access this protected link."
MESSAGE_ERROR_LINK_PASSWORD_INVALID = "Incorrect passphrase. Please try again."
MESSAGE_ERROR_UNLOCK_RATE_LIMITED = (
    "Too many incorrect passphrase attempts. Please wait a minute and try again."
)
MESSAGE_ERROR_OG_IMAGE_INVALID = "Social preview image must be a valid public http or https URL."
MESSAGE_ERROR_QR_LOGO_INVALID = "Custom logo must be a valid PNG, JPEG, or WebP image."
MESSAGE_ERROR_QR_LOGO_TOO_LARGE = "Custom logo file size must not exceed 512 KB."
MESSAGE_ERROR_METADATA_FETCH_FAILED = "Unable to fetch metadata from destination URL."
MESSAGE_ERROR_ROUTING_RULES_REQUIRED = (
    "Smart routing mode requires between 1 and 20 valid routing rules."
)
MESSAGE_ERROR_ROUTING_RULE_EMPTY = (
    "Each smart routing rule must specify at least one condition (Country, OS, or Device)."
)
MESSAGE_ERROR_AB_VARIANTS_REQUIRED = (
    "A/B split testing requires between 2 and 5 destination variants."
)
MESSAGE_ERROR_AB_WEIGHTS_SUM = "A/B split test variant weights must sum to exactly 100."
MESSAGE_ERROR_AB_LABELS_UNIQUE = "A/B split test variant labels must be unique per link."
MESSAGE_ERROR_TAGS_LIMIT = "A link can have at most 10 campaign tags."
MESSAGE_ERROR_TAG_NOT_FOUND = "Campaign tag was not found."
MESSAGE_ERROR_CSV_INVALID = "Please upload a valid UTF-8 CSV file (up to 1 MB and 250 rows)."
MESSAGE_ERROR_CSV_TOO_MANY_ROWS = "CSV import is limited to 250 link rows per upload."
MESSAGE_ERROR_CSV_MISSING_URL_COL = (
    "CSV header must include an 'original_url' (or 'url') column."
)
MESSAGE_ERROR_QR_ZIP_EMPTY = "No accessible links matched your QR ZIP export selection."
