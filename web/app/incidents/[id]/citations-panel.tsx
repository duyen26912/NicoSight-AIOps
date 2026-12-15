"use client";

// Tab "Nguồn tham khảo" (G4-13, F9): tài liệu RAG mà kết luận dựa vào (rca.citations, G4-08), nhóm theo loại nguồn.
// Tách khỏi tab "Bằng chứng": đây là tài liệu tham khảo, không phải quan sát về sự cố.
import {
  ArrowUpRightIcon,
  BookOpenIcon,
  CircleXIcon,
  DatabaseIcon,
  FileTextIcon,
  LibraryIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { SOURCE_LABEL } from "@/app/memory/display";
import { MarkdownLite } from "@/components/markdown-lite";
import { RunbookViewer } from "@/components/runbook-viewer";
import { EmptyState } from "@/components/states/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import type { Citation, IncidentDetail, KnowledgeSource } from "@/lib/types";

import { citationHeading, groupCitations, postMortemCitationHref } from "./citations";
import { SectionTitle } from "./evidence-cards";

const SOURCE_ICON: Record<KnowledgeSource, LucideIcon> = {
  runbook: BookOpenIcon,
  train_incident: DatabaseIcon,
  rejection: CircleXIcon,
  postmortem: FileTextIcon,
};

function CitationCard({ citation, onOpenRunbook }: { citation: Citation; onOpenRunbook: (ref: string) => void }) {
  const { title, section } = citationHeading(citation);
  const Icon = SOURCE_ICON[citation.source];
  const postMortem = citation.source === "postmortem" ? postMortemCitationHref(citation.ref) : null;
  return (
    <li className="flex min-w-0 flex-col gap-2 rounded-lg border bg-card p-3">
      <div className="flex items-start gap-2">
        <Icon className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <div className="min-w-0">
          <p className="text-sm font-semibold text-foreground wrap-break-word">{title}</p>
          {section ? <p className="text-xs text-muted-foreground">Mục: {section}</p> : null}
        </div>
      </div>
      {citation.excerpt ? (
        <MarkdownLite untrusted={citation.source === "postmortem"} source={citation.excerpt} className="space-y-2 rounded-md bg-muted/50 p-3 text-sm leading-6" />
      ) : null}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-1">
        <Badge variant="outline" className="max-w-full font-mono" title={citation.location || undefined}>
          <span className="truncate">{citation.ref}</span>
        </Badge>
        {citation.source === "runbook" ? (
          <Button variant="outline" size="sm" onClick={() => onOpenRunbook(citation.ref)}>
            <BookOpenIcon aria-hidden />
            Mở runbook
          </Button>
        ) : citation.source === "rejection" ? (
          <Link href="/memory?tab=rejections" className={buttonVariants({ variant: "outline", size: "sm" })}>
            Xem trong Kho tri thức
            <ArrowUpRightIcon aria-hidden />
          </Link>
        ) : postMortem ? (
          <Link href={postMortem} className={buttonVariants({ variant: "outline", size: "sm" })}>
            Mở post-mortem
            <ArrowUpRightIcon aria-hidden />
          </Link>
        ) : null}
      </div>
    </li>
  );
}

export function CitationsPanel({ incident }: { incident: IncidentDetail }) {
  const [runbook, setRunbook] = useState<string | null>(null);
  const groups = groupCitations(incident.rca?.citations);

  if (!groups.length) {
    return (
      <div className="p-4">
        <EmptyState icon={LibraryIcon}>
          {incident.rca ? "Kết luận này không trích tài liệu tham khảo nào." : "Chưa có kết quả chẩn đoán."}
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="space-y-5 p-4">
      <div className="space-y-1">
        <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight text-foreground">
          <LibraryIcon className="size-4 shrink-0 text-primary" aria-hidden />
          Nguồn tham khảo ({groups.reduce((n, g) => n + g.items.length, 0)})
        </h3>
        <p className="text-xs leading-relaxed text-muted-foreground">
          Tài liệu agent đã tra được trong lượt chẩn đoán này. Đây là tài liệu tham khảo, không phải bằng chứng của sự cố.
        </p>
      </div>
      {groups.map((g) => (
        <section key={g.source}>
          <SectionTitle icon={SOURCE_ICON[g.source]}>
            {SOURCE_LABEL[g.source]} ({g.items.length})
          </SectionTitle>
          <ul className="grid gap-3 @3xl:grid-cols-2">
            {g.items.map((c, i) => (
              <CitationCard key={`${c.ref}-${i}`} citation={c} onOpenRunbook={setRunbook} />
            ))}
          </ul>
        </section>
      ))}
      <RunbookViewer target={runbook} onClose={() => setRunbook(null)} onNavigate={setRunbook} />
    </div>
  );
}
