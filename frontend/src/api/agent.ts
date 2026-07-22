import { apiFetch } from "./client";

export interface AgentResult {
  agent: string;
  prompt: string;
  response: string;
}

export async function askAgent(prompt: string): Promise<AgentResult> {
  return apiFetch("/agents/", {
    method: "POST",
    body: JSON.stringify({ prompt }),
  });
}
