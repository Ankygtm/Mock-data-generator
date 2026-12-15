import { useMemo, useState, type FormEvent } from "react";
import { MessageCircle, Send, X } from "lucide-react";
import { buildAgentIframeUrl, buildUserContextPayload } from "../../lib/agentEmbed";
import { useAuth } from "../auth/AuthContext";

const STORAGE_PUBLIC_BOT_KEY = "mediciti_public_chatbot_url";
const ENV_PUBLIC_BOT_URL =
  (import.meta.env.VITE_PUBLIC_CHATBOT_URL as string | undefined)?.trim() ?? "";
const AGENT_PARAM_NAME =
  (import.meta.env.VITE_AGENT_USER_PARAM as string | undefined)?.trim() || "user";

export function FloatingChatbotWidget() {
  const { user } = useAuth();
  const [isOpen, setIsOpen] = useState(false);
  const [hasOpened, setHasOpened] = useState(false);
  const [savedUrl, setSavedUrl] = useState<string>(() => {
    const stored = localStorage.getItem(STORAGE_PUBLIC_BOT_KEY);
    return (stored ?? ENV_PUBLIC_BOT_URL).trim();
  });
  const [draftUrl, setDraftUrl] = useState(savedUrl);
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

  const iframeResult = useMemo<{ url: string | null; error: string | null }>(() => {
    if (!savedUrl) return { url: null, error: null };
    try {
      return {
        url: buildAgentIframeUrl(savedUrl, userPayload, AGENT_PARAM_NAME),
        error: null,
      };
    } catch (err) {
      return {
        url: null,
        error: err instanceof Error ? err.message : "Invalid chatbot URL.",
      };
    }
  }, [savedUrl, userPayload]);

  const handleApplyUrl = (e: FormEvent) => {
    e.preventDefault();
    setUrlError(null);
    const trimmed = draftUrl.trim();
    if (!trimmed) {
      localStorage.removeItem(STORAGE_PUBLIC_BOT_KEY);
      setSavedUrl("");
      return;
    }
    try {
      buildAgentIframeUrl(trimmed, userPayload, AGENT_PARAM_NAME);
      localStorage.setItem(STORAGE_PUBLIC_BOT_KEY, trimmed);
      setSavedUrl(trimmed);
    } catch (err) {
      setUrlError(err instanceof Error ? err.message : "Invalid URL.");
    }
  };

  const handleToggle = () => {
    setIsOpen((prev) => {
      const next = !prev;
      if (next) {
        setHasOpened(true);
      }
      return next;
    });
  };

  const shouldMountFrame = hasOpened || isOpen || Boolean(iframeResult.url);

  return (
    <div className="fixed bottom-5 right-5 z-40 flex flex-col items-end gap-3">
      {shouldMountFrame ? (
        <div
          role="dialog"
          aria-label="Nepal Mediciti Chatbot"
          aria-hidden={!isOpen}
          className={
            isOpen
              ? "flex h-[720px] max-h-[calc(100vh-5.5rem)] w-[400px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl"
              : "hidden"
          }
        >
          {iframeResult.url ? (
            <iframe
              src={iframeResult.url}
              title="Nepal Mediciti Chatbot"
              className="h-full w-full flex-1 border-0"
              allow="clipboard-write; microphone"
            />
          ) : (
            <div className="flex flex-1 flex-col justify-between p-4 text-xs text-slate-600">
              <div className="space-y-3">
                <div className="rounded-xl bg-slate-100 p-3 text-slate-700">
                  Hello! Welcome to <strong>Nepal Mediciti Hospital</strong>. Connect your
                  chatbot agent URL below (or via <code>VITE_PUBLIC_CHATBOT_URL</code>) to
                  chat with our live assistant and book OPD appointments.
                </div>
                {urlError || iframeResult.error ? (
                  <p role="alert" className="text-rose-600">
                    {urlError ?? iframeResult.error}
                  </p>
                ) : null}
              </div>

              <form onSubmit={handleApplyUrl} className="space-y-2 border-t border-slate-100 pt-3">
                <label htmlFor="public-bot-url" className="block font-medium text-slate-700">
                  Chatbot Agent URL (optional)
                </label>
                <div className="flex gap-1.5">
                  <input
                    id="public-bot-url"
                    type="url"
                    value={draftUrl}
                    onChange={(e) => setDraftUrl(e.target.value)}
                    placeholder="https://your-chatbot-url/embed"
                    className="flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs focus:border-brand-600 focus:outline-none"
                  />
                  <button
                    type="submit"
                    aria-label="Load chatbot URL"
                    className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 font-semibold text-white hover:bg-brand-700"
                  >
                    <Send className="h-3.5 w-3.5" />
                  </button>
                </div>
              </form>
            </div>
          )}
        </div>
      ) : null}

      <button
        type="button"
        onClick={handleToggle}
        aria-expanded={isOpen}
        aria-label={isOpen ? "Close Mediciti Chatbot" : "Open Mediciti Chatbot"}
        className="inline-flex items-center gap-2 rounded-full bg-brand-600 px-4 py-3 text-sm font-semibold text-white shadow-lg transition hover:bg-brand-700 focus:outline-none focus:ring-2 focus:ring-brand-600 focus:ring-offset-2"
      >
        {isOpen ? (
          <X className="h-5 w-5" />
        ) : (
          <MessageCircle className="h-5 w-5" />
        )}
        <span>{isOpen ? "Close Chat" : "Chat with Mediciti"}</span>
      </button>
    </div>
  );
}
