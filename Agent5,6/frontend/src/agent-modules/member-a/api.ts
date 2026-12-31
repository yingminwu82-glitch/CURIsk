import type { ApiEnvelope } from "./types";
import { memberATranslate } from "./i18n";

const agent1Base = (
  import.meta.env.VITE_AGENT1_BASE_URL as string | undefined
)?.replace(/\/$/, "");
const agent2Base = (
  import.meta.env.VITE_AGENT2_BASE_URL as string | undefined
)?.replace(/\/$/, "");

const isLocalDevelopment =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1");
const sameOrigin = typeof window !== "undefined" ? window.location.origin : "";

export const AGENT1_BASE =
  agent1Base ||
  (isLocalDevelopment ? "http://127.0.0.1:8101" : `${sameOrigin}/agent1`);
export const AGENT2_BASE =
  agent2Base ||
  (isLocalDevelopment ? "http://127.0.0.1:8102" : `${sameOrigin}/agent2`);

export class ApiRequestError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ApiRequestError";
  }
}

async function request<T>(
  base: string,
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<T> {
  const url = new URL(path.replace(/^\/+/, ""), `${base}/`);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value === undefined || value === null) {
        continue;
      }
      url.searchParams.set(key, String(value));
    }
  }
  let response: Response;
  try {
    response = await fetch(url.toString(), {
      headers: { Accept: "application/json" },
    });
  } catch (error) {
    throw new ApiRequestError(
      memberATranslate("Cannot connect to service {base}: {error}", {
        base,
        error: error instanceof Error ? error.message : String(error),
      }),
    );
  }
  let payload: ApiEnvelope<T>;
  try {
    payload = (await response.json()) as ApiEnvelope<T>;
  } catch {
    throw new ApiRequestError(
      memberATranslate("The service returned an unreadable response (HTTP {status})", {
        status: response.status,
      }),
    );
  }
  if (!response.ok || payload.status === "failed") {
    const message =
      payload.errors?.[0]?.message ||
      memberATranslate("Request failed (HTTP {status})", { status: response.status });
    throw new ApiRequestError(message);
  }
  if (payload.data === null) {
    throw new ApiRequestError(memberATranslate("The service returned no data"));
  }
  return payload.data;
}

export function getAgent1<T>(
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<T> {
  return request<T>(AGENT1_BASE, path, params);
}

export function getAgent2<T>(
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<T> {
  return request<T>(AGENT2_BASE, path, params);
}

export async function checkAgentHealth(base: string): Promise<boolean> {
  try {
    const response = await fetch(`${base}/health`, {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) {
      return false;
    }
    const payload = (await response.json()) as ApiEnvelope<unknown>;
    return payload.status === "success";
  } catch {
    return false;
  }
}
