export interface ApiEnvelope<T> {
  success: boolean
  message: string
  data: T
  error_code?: string
}

export interface ValidationFieldError {
  field: string
  message: string
}
