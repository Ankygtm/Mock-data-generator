import { AgentAssistantPage } from "../AgentAssistantPage";

const ENV_AGENT_URL =
  (import.meta.env.VITE_STAKEHOLDER_AGENT_URL as string | undefined)?.trim() ?? "";

export function StakeholderAiAssistantPage() {
  return (
    <AgentAssistantPage
      iframeTitle="Nepal Mediciti Stakeholder AI Assistant"
      storageKey="mediciti_stakeholder_agent_url"
      envUrl={ENV_AGENT_URL}
      envVarName="VITE_STAKEHOLDER_AGENT_URL"
    />
  );
}
