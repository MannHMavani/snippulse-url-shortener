"""Authentication validation and authorization error messages."""

MESSAGE_ERROR_EMAIL_EXISTS = "An account with this email already exists."
MESSAGE_ERROR_INVALID_CREDENTIALS = "Invalid email or password."
MESSAGE_ERROR_CURRENT_PASSWORD_INVALID = "Current password is incorrect."
MESSAGE_ERROR_PASSWORD_TOO_SHORT = "Password must be at least 10 characters long."
MESSAGE_ERROR_PASSWORD_TOO_LONG = "Password must not exceed 128 characters."
MESSAGE_ERROR_PASSWORD_WEAK = "Please choose a stronger, less predictable password."
MESSAGE_ERROR_PASSWORD_BREACHED = (
    "This password has appeared in a known data breach. Please choose a different password."
)
MESSAGE_ERROR_RESET_TOKEN_INVALID = "Password reset token is invalid or has expired."
MESSAGE_ERROR_UNAUTHORIZED = "Authentication required."
MESSAGE_ERROR_INVALID_TOKEN = "Session is invalid or expired."
MESSAGE_ERROR_ACCOUNT_INACTIVE = "Account is inactive."
MESSAGE_ERROR_CSRF_FAILED = "Invalid or missing CSRF verification token."
MESSAGE_ERROR_API_KEY_INVALID = "Invalid, expired, or revoked API key."
MESSAGE_ERROR_API_KEY_SCOPE = "API key lacks required permission scope."
MESSAGE_ERROR_API_KEY_NOT_FOUND = "API key was not found."
MESSAGE_ERROR_GOOGLE_NOT_CONFIGURED = "Google Sign-In is not configured on this server."
MESSAGE_ERROR_GOOGLE_STATE_INVALID = "Google Sign-In session expired or invalid. Please try again."
MESSAGE_ERROR_GOOGLE_EXCHANGE_FAILED = "Unable to verify Google authorization code."
MESSAGE_ERROR_GOOGLE_EMAIL_UNVERIFIED = (
    "Your Google account email must be verified to sign in."
)
MESSAGE_ERROR_GOOGLE_ACCOUNT_CONFLICT = (
    "This email is already linked to a different Google account."
)
MESSAGE_ERROR_CURRENT_PASSWORD_REQUIRED = "Current password is required to update password."
