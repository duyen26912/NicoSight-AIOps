import type { Metadata } from "next";

import { SettingsView } from "./settings-view";

export const metadata: Metadata = { title: "Cài đặt · ITOPS-03" };

export default function SettingsPage() {
  return <SettingsView />;
}
