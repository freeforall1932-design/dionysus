/**
 * One error model for every phase, each carrying a stable code and a message
 * written for the person using the script (not for a stack trace reader).
 */

export const ERRORS = {
  NOT_A_VIEWER: "NOT_A_VIEWER",
  NO_PAGES_FOUND: "NO_PAGES_FOUND",
  INCOMPLETE_CAPTURE: "INCOMPLETE_CAPTURE",
  SCROLL_CONTAINER_NOT_FOUND: "SCROLL_CONTAINER_NOT_FOUND",
  CAPTURE_FAILED: "CAPTURE_FAILED",
  ASSEMBLY_FAILED: "ASSEMBLY_FAILED",
  SAVE_FAILED: "SAVE_FAILED",
  INVALID_OPTION: "INVALID_OPTION",
  TIMEOUT: "TIMEOUT",
  ABORTED: "ABORTED",
  UNKNOWN: "UNKNOWN",
} as const;

export type ErrorCode = (typeof ERRORS)[keyof typeof ERRORS];

export class RescueError extends Error {
  readonly code: ErrorCode;
  readonly details: unknown;

  constructor(code: ErrorCode, message: string, details: unknown = null) {
    super(message);
    this.name = "RescueError";
    this.code = code;
    this.details = details;
  }
}

export function fail(code: ErrorCode, message: string, details: unknown = null): never {
  throw new RescueError(code, message, details);
}

export function isRescueError(error: unknown): error is RescueError {
  return error instanceof RescueError;
}

export function isAbortError(error: unknown): boolean {
  if (!error) return false;
  if (error instanceof DOMException && error.name === "AbortError") return true;
  if (error instanceof Error && error.name === "AbortError") return true;
  return error instanceof Error && /aborted/i.test(error.message);
}

export function normalizeError(error: unknown): RescueError {
  if (isRescueError(error)) return error;
  if (isAbortError(error)) return new RescueError(ERRORS.ABORTED, "Canceled");
  const message = error instanceof Error && error.message ? error.message : "Unknown failure";
  if (/not loaded|no intrinsic size|failed to draw/i.test(message)) {
    return new RescueError(
      ERRORS.CAPTURE_FAILED,
      "A page was still rendering. Scroll through the document once, then retry.",
      { cause: message },
    );
  }
  return new RescueError(ERRORS.UNKNOWN, message, { cause: error });
}
