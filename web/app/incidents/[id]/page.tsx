import type { Metadata } from "next";

import { IncidentDetailView } from "./incident-detail";

export async function generateMetadata({ params }: PageProps<"/incidents/[id]">): Promise<Metadata> {
  const { id } = await params;
  return { title: `Incident ${id} · ITOPS-03` };
}

export default async function IncidentDetailPage({ params }: PageProps<"/incidents/[id]">) {
  const { id } = await params;
  return <IncidentDetailView id={id} />;
}
