import { ApiError } from "./client";

export function apiErrorMessage(err: unknown, fallback = "Something went wrong."): string {
  if (err instanceof ApiError && err.body && typeof err.body === "object") {
    const body = err.body as Record<string, unknown>;
    if (typeof body.detail === "string") return body.detail;
    const flattened = Object.values(body)
      .flat()
      .filter((v): v is string => typeof v === "string");
    if (flattened.length) return flattened.join(" ");
  }
  return fallback;
}
