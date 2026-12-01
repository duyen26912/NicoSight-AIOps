import type { Metadata } from "next";

import { AgentChat } from "./agent-chat";

export const metadata: Metadata = { title: "Trợ lý AI · ITOPS-03" };

export default function AgentPage() {
  return <AgentChat />;
}
