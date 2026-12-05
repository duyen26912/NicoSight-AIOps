"use client";

// Card "Thông tin incident" (cột phải, 35%, dưới khu vực Tabs): bảng Key – Value gọn, một card duy nhất.
// Chỉ hiển thị dữ liệu backend có — không có trường nào thì hiện "—" (không đoán):
//   - Namespace: label `namespace` của các alert đã gom (IncidentDetail không có trường namespace riêng).
//   - Người phụ trách: Incident Commander (G5-21, `commander`); chưa có → "Chưa có người nhận".
import { InfoIcon } from "lucide-react";
import type { ReactNode } from "react";

import { CopyIdButton } from "@/components/copy-id-button";
import { SeverityBadge, StatusBadge } from "@/components/incident-badges";
import { alertCountLabel, formatDateTime, incidentSummary, needsHumanAction } from "@/components/incident-display";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import type { IncidentDetail } from "@/lib/types";
import { cn } from "@/lib/utils";

import { CommanderName } from "./commander-control";

const SOURCE_LABEL: Record<string, string> = {
  alertmanager: "Alertmanager",
  pagerduty: "PagerDuty",
  anomaly: "Detector bất thường",
};

const uniq = (xs: (string | null | undefined)[]) => [...new Set(xs.filter((x): x is string => !!x))];

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid min-h-10 grid-cols-[8.5rem_minmax(0,1fr)] items-center gap-3 px-4 py-2 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0 wrap-break-word">{children}</dd>
    </div>
  );
}

const Empty = ({ title }: { title?: string }) => (
  <span className="text-muted-foreground" title={title}>
    —
  </span>
);

export function IncidentInfoCard({ incident, className }: { incident: IncidentDetail; className?: string }) {
  const name = incidentSummary(incident);
  const suspect = incident.rca?.root_cause ?? incident.root_cause;
  const namespaces = uniq(incident.alerts.map((a) => a.labels?.namespace));
  const sources = uniq(incident.alerts.map((a) => a.source));

  return (
    <Card aria-labelledby="incident-info-heading" className={cn("gap-0 py-0", className)}>
      <CardHeader className="border-b py-3">
        <CardTitle id="incident-info-heading" className="flex items-center gap-2 font-semibold">
          <InfoIcon className="size-4 text-primary" aria-hidden />
          Thông tin incident
        </CardTitle>
      </CardHeader>
      <dl className="divide-y">
        <Row label="Mã incident">
          <span className="flex min-w-0 items-center gap-1">
            <span className="truncate font-mono">{incident.id}</span>
            <CopyIdButton value={incident.id} />
          </span>
        </Row>
        <Row label="Tên sự cố">{name ? <span className="font-medium">{name}</span> : <Empty />}</Row>
        <Row label="Mức độ">
          <SeverityBadge severity={incident.severity} />
        </Row>
        <Row label="Trạng thái">
          <StatusBadge status={incident.status} needsHuman={needsHumanAction(incident)} />
        </Row>
        {incident.resolved_at ? (
          <Row label="Xử lý xong">
            <span className="tabular-nums">{formatDateTime(incident.resolved_at)}</span>
          </Row>
        ) : null}
        <Row label="Service nghi vấn">
          {suspect ? (
            <span className="font-mono">{suspect}</span>
          ) : incident.services.length ? (
            <span className="font-mono">{incident.services.join(", ")}</span>
          ) : (
            <Empty />
          )}
        </Row>
        <Row label="Namespace">{namespaces.length ? <span className="font-mono">{namespaces.join(", ")}</span> : <Empty />}</Row>
        <Row label="Số alert">
          <span className="tabular-nums">{alertCountLabel(incident.alert_ids.length)}</span>
        </Row>
        <Row label="Nguồn">{sources.length ? sources.map((s) => SOURCE_LABEL[s] ?? s).join(", ") : <Empty />}</Row>
        <Row label="Người phụ trách">
          <CommanderName incident={incident} />
        </Row>
      </dl>
    </Card>
  );
}
