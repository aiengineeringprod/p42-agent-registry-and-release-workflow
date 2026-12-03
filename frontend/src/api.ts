import type { ErrorEnvelope } from "./types";

export class ApiFailure extends Error {
  constructor(
    public status: number,
    public code: string,
    public requestId: string,
    message: string,
    public details: Record<string, unknown> | null,
  ) {
    super(message);
  }
}

export interface ApiOptions {
  method?: string;
  body?: unknown;
  idempotencyKey?: string;
}

/**
 * Call the registry API. The key travels only in the X-API-Key header and is held in memory by the caller.
 * Errors arrive as {"error": {code, message, details}, request_id} and are raised as ApiFailure.
 */
export async function apiFetch<T>(path: string, key: string, options: ApiOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", "X-API-Key": key };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;
  let response: Response;
  try {
    response = await fetch(path, {
      method: options.method ?? "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  } catch {
    throw new ApiFailure(0, "network_error", "", "The API could not be reached", null);
  }
  const text = await response.text();
  const parsed = text ? (JSON.parse(text) as unknown) : null;
  if (!response.ok) {
    const envelope = (parsed ?? {}) as Partial<ErrorEnvelope>;
    throw new ApiFailure(
      response.status,
      envelope.error?.code ?? "http_error",
      envelope.request_id ?? "",
      envelope.error?.message ?? `Request failed with ${response.status}`,
      envelope.error?.details ?? null,
    );
  }
  return parsed as T;
}

/** A fresh Idempotency-Key for one user action. Reusing it for the same action makes a retry safe. */
export function newIdempotencyKey(): string {
  return `ui-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
