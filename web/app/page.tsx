import Link from "next/link";

export default function OverviewPage() {
  return (
    <main className="p-6">
      <h1 className="text-2xl font-semibold">Tổng quan</h1>
      <Link href="/incidents" className="text-blue-600 underline">
        Xem danh sách incident
      </Link>
    </main>
  );
}