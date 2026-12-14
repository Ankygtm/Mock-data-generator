import type { UserOut } from "./types";

export interface AgentUserContext {
  name: string;
  username: string;
  email: string;
}

export function buildUserContextPayload(
  user: Pick<UserOut, "name" | "username" | "email">
): AgentUserContext {
  return {
    name: user.name ?? "",
    username: user.username ?? "",
    email: user.email ?? "",
  };
}

/**
 * UTF-8 safe Base64 encoding of JSON payload `{"name":"","username":"","email":""}`.
 */
export function encodeBase64Json(payload: AgentUserContext): string {
  const json = JSON.stringify(payload);
  const bytes = new TextEncoder().encode(json);
  let binary = "";
  for (const byte of bytes) {
    binary += String.fromCharCode(byte);
  }
  return btoa(binary);
}

/**
 * Appends the Base64-encoded user context JSON as a query parameter to a valid http(s) agent URL.
 */
export function buildAgentIframeUrl(
  rawUrl: string,
  user: Pick<UserOut, "name" | "username" | "email">,
  paramName = "user"
): string {
  const trimmed = rawUrl.trim();
  if (!trimmed) {
    throw new Error("Agent URL is required.");
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    throw new Error("Enter a valid URL starting with http:// or https://.");
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Only http:// and https:// agent URLs are supported.");
  }

  const encoded = encodeBase64Json(buildUserContextPayload(user));
  parsed.searchParams.set(paramName, encoded);
  return parsed.toString();
}
