import { useMemo, useState, type FormEvent } from "react";
import { Bot } from "lucide-react";
import { buildAgentIframeUrl, buildUserContextPayload } from "../../lib/agentEmbed";
import { useAuth } from "../auth/AuthContext";

const AGENT_PARAM_NAME =
  (import.meta.env.VITE_AGENT_USER_PARAM as string | undefined)?.trim() || "user";

interface AgentAssistantPageProps {
  iframeTitle: string;
  storageKey: string;
  envUrl: string;
  envVarName: string;
}

export function AgentAssistantPage({
  iframeTitle,
  storageKey,
  envUrl,
  envVarName,
}: AgentAssistantPageProps) {
  const { user } = useAuth();
  const [savedUrl, setSavedUrl] = useState<string>(() => {
    const stored = localStorage.getItem(storageKey);
    return (stored ?? envUrl).trim();
  });
  const [draftUrl, setDraftUrl] = useState<string>(savedUrl);
  const [urlError, setUrlError] = useState<string | null>(null);

  const userName = user?.name ?? "";
  const userUsername = user?.username ?? "";
  const userEmail = user?.email ?? "";

  const userPayload = useMemo(
    () =>
      buildUserContextPayload({
        name: userName,
        username: userUsername,
        email: userEmail,
      }),
    [userName, userUsername, userEmail]
  );

  const embedResult = useMemo<{ url: string | null; error: string | null }>(() => {
    if (!savedUrl) {
      return { url: null, error: null };
    }
    try {
      return {
        url: buildAgentIframeUrl(savedUrl, userPayload, AGENT_PARAM_NAME),
        error: null,
      };
    } catch (err) {
      return {
        url: null,
        error: err instanceof Error ? err.message : "Invalid agent URL.",
      };
    }
  }, [savedUrl, userPayload]);

  const handleSaveUrl = (e: FormEvent) => {
    e.preventDefault();
    setUrlError(null);
    const trimmed = draftUrl.trim();
    if (!trimmed) {
      localStorage.removeItem(storageKey);
      setSavedUrl("");
      return;
    }
    try {
      buildAgentIframeUrl(trimmed, userPayload, AGENT_PARAM_NAME);
      localStorage.setItem(storageKey, trimmed);
      setSavedUrl(trimmed);
    } catch (err) {
      setUrlError(err instanceof Error ? err.message : "Invalid URL.");
    }
  };

  if (embedResult.url) {
    return (
      <div className="h-[calc(100vh-3rem)] min-h-[700px] w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        <iframe
          src={embedResult.url}
          title={iframeTitle}
          className="h-full w-full border-0"
          allow="clipboard-write; microphone"
        />
      </div>
    );
  }

  return (
    <div className="flex h-[calc(100vh-3rem)] min-h-[540px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
      <Bot className="mb-3 h-10 w-10 text-brand-600" />
      <p className="mb-4 max-w-md text-xs text-slate-600">
        Connect your agent URL below or set <code>{envVarName}</code> in{" "}
        <code>frontend/.env</code>.
      </p>
      <form onSubmit={handleSaveUrl} className="flex w-full max-w-md gap-2">
        <input
          type="url"
          value={draftUrl}
          onChange={(e) => setDraftUrl(e.target.value)}
          placeholder="https://your-agent-url/embed"
          aria-label="AI Assistant Agent URL"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-brand-600 focus:outline-none"
        />
        <button
          type="submit"
          className="rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700"
        >
          Connect
        </button>
      </form>
      {urlError || embedResult.error ? (
        <p role="alert" className="mt-2 text-xs text-rose-600">
          {urlError ?? embedResult.error}
        </p>
      ) : null}
    </div>
  );
}
