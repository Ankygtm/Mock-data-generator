import { AgentAssistantPage } from "../AgentAssistantPage";

const ENV_DOCTOR_AGENT_URL =
  (import.meta.env.VITE_DOCTOR_AGENT_URL as string | undefined)?.trim() ?? "";

export function DoctorAiAssistantPage() {
  return (
    <AgentAssistantPage
      iframeTitle="Nepal Mediciti Doctor AI Assistant"
      storageKey="mediciti_doctor_agent_url"
      envUrl={ENV_DOCTOR_AGENT_URL}
      envVarName="VITE_DOCTOR_AGENT_URL"
    />
  );
}
