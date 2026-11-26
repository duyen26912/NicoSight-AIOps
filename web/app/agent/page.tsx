import type { Metadata } from "next";

import { AgentChat } from "./agent-chat";

export const metadata: Metadata = { title: "AI Agent · ITOPS-03" };

export default function AgentPage() {
  return <AgentChat />;
}
