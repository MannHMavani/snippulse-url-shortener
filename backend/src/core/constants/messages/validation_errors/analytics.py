"""Analytics validation error messages."""

MESSAGE_ERROR_DATE_RANGE_INCOMPLETE = (
    "Both start_date and end_date are required when filtering by a custom date range."
)
MESSAGE_ERROR_DATE_RANGE_ORDER = "start_date must be on or before end_date."
MESSAGE_ERROR_DATE_RANGE_TOO_LARGE = "Custom date range cannot exceed 365 days."
MESSAGE_ERROR_DATE_RANGE_FUTURE = "start_date cannot be in the future."
