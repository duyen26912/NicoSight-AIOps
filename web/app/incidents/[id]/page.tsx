export default async function IncidentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <main className="p-6"><h1 className="text-2xl font-semibold">Incident {id}</h1></main>;
}