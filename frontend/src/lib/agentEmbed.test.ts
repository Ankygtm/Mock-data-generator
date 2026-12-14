import { describe, expect, it } from "vitest";
import {
  buildAgentIframeUrl,
  buildUserContextPayload,
  encodeBase64Json,
} from "./agentEmbed";

function decodeBase64Utf8(b64: string): string {
  const binary = atob(b64);
  const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

describe("agentEmbed", () => {
  it("builds and base64-encodes exact user context JSON", () => {
    const payload = buildUserContextPayload({
      name: "Suresh Rajbhandari",
      username: "stakeholder",
      email: "stakeholder@nepalmediciti.demo.np",
    });
    expect(payload).toEqual({
      name: "Suresh Rajbhandari",
      username: "stakeholder",
      email: "stakeholder@nepalmediciti.demo.np",
    });

    const b64 = encodeBase64Json(payload);
    const decoded = JSON.parse(decodeBase64Utf8(b64));
    expect(decoded).toEqual(payload);
  });

  it("handles Unicode names safely during Base64 encoding", () => {
    const payload = buildUserContextPayload({
      name: "डा. अनीता श्रेष्ठ",
      username: "director",
      email: "director@nepalmediciti.demo.np",
    });
    const url = buildAgentIframeUrl("https://agent.mediciti.example/embed", payload);
    const parsed = new URL(url);
    const param = parsed.searchParams.get("user");
    expect(param).toBeTruthy();
    expect(JSON.parse(decodeBase64Utf8(param as string))).toEqual(payload);
  });

  it("preserves existing query params on the agent URL", () => {
    const url = buildAgentIframeUrl(
      "https://agent.mediciti.example/chat?theme=light&org=mediciti",
      {
        name: "Stakeholder",
        username: "stakeholder",
        email: "stakeholder@nepalmediciti.demo.np",
      }
    );
    const parsed = new URL(url);
    expect(parsed.searchParams.get("theme")).toBe("light");
    expect(parsed.searchParams.get("org")).toBe("mediciti");
    expect(parsed.searchParams.get("user")).toBeTruthy();
  });

  it("rejects non-http URLs such as javascript:", () => {
    expect(() =>
      buildAgentIframeUrl("javascript:alert(1)", {
        name: "Test",
        username: "test",
        email: "test@example.com",
      })
    ).toThrow(/http/);
  });
});
