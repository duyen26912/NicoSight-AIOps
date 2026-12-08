// 4 thẻ tóm tắt của trang Chi phí LLM: icon + tiêu đề, con số, cột nhỏ, một dòng diễn giải.
// Nút ⓘ giải thích thuật ngữ. Mọi số và cột lấy từ GET /finops/summary; backend không có số kỳ trước nên không so sánh.
import { CircleDollarSignIcon, CoinsIcon, HashIcon, TimerIcon, TriangleAlertIcon, type LucideIcon } from "lucide-react";

import { InfoHint } from "@/components/info-hint";
import { Card } from "@/components/ui/card";
import type { FinOpsSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

import { componentLabel, formatCount, formatDay, formatMs, formatPercent, formatUsd, totalTokens } from "./display";

interface Bar {
  label: string;
  value: number;
  text: string;
}

/** Cột nhỏ: một cột tô màu (`active`), còn lại xám. Rê chuột vào cột để xem số. */
function MiniBars({ bars, active, label }: { bars: Bar[]; active: number; label: string }) {
  const max = Math.max(...bars.map((b) => b.value), 0);
  if (max <= 0) return null;
  return (
    <div role="img" aria-label={`${label}: ${bars.map((b) => `${b.label} ${b.text}`).join(", ")}`} className="flex h-12 shrink-0 items-end gap-1">
      {bars.map((b, i) => (
        <span
          key={`${b.label}-${i}`}
          title={`${b.label}: ${b.text}`}
          className={cn("rounded-sm", bars.length > 4 ? "w-1.5" : "w-2", i === active ? "bg-success" : "bg-foreground/10")}
          // Cột có giá trị 0 vẫn hiện một vạch thấp để thấy đủ số mốc.
          style={{ height: `${Math.max((b.value / max) * 100, 8)}%` }}
        />
      ))}
    </div>
  );
}

function SummaryCard({
  title,
  icon: Icon,
  iconClassName,
  hint,
  value,
  valueClassName,
  bars,
  active,
  barsLabel,
  note,
}: {
  title: string;
  icon: LucideIcon;
  iconClassName: string;
  hint: string;
  value: string;
  valueClassName?: string;
  bars: Bar[];
  active: number;
  barsLabel: string;
  note: string;
}) {
  return (
    <Card className="justify-between gap-4 p-4 sm:p-5">
      <div className="flex min-w-0 items-center gap-3">
        <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-lg", iconClassName)} aria-hidden>
          <Icon className="size-4.5" />
        </span>
        <h2 className="min-w-0 text-base leading-6 font-semibold text-foreground">{title}</h2>
        <InfoHint title={title} className="-ml-2">
          {hint}
        </InfoHint>
      </div>
      <div className="flex items-end justify-between gap-3">
        <span className={cn("min-w-0 text-[1.75rem] leading-9 font-semibold tracking-tight text-foreground tabular-nums", valueClassName)}>{value}</span>
        <MiniBars bars={bars} active={active} label={barsLabel} />
      </div>
      <p className="text-xs text-muted-foreground">{note}</p>
    </Card>
  );
}

const largest = (bars: Bar[]) => bars.reduce((best, b, i) => (b.value > bars[best].value ? i : best), 0);

export function SummaryCards({ data }: { data: FinOpsSummary }) {
  const { totals, budget, llm_latency_ms: latency } = data;
  const costByComponent = data.by_component.map((g) => ({ label: componentLabel(g.key), value: g.cost_usd, text: formatUsd(g.cost_usd) }));
  const tokensByComponent = data.by_component.map((g) => ({
    label: componentLabel(g.key),
    value: totalTokens(g),
    text: `${formatCount(totalTokens(g))} token`,
  }));
  const costByDay = data.by_day.slice(-7).map((d) => ({ label: formatDay(d.date), value: d.cost_usd, text: formatUsd(d.cost_usd) }));
  const latencyBars = latency.count
    ? [
        { label: "p50", value: latency.p50 ?? 0, text: formatMs(latency.p50) },
        { label: "p90", value: latency.p90 ?? 0, text: formatMs(latency.p90) },
        { label: "Cao nhất", value: latency.max ?? 0, text: formatMs(latency.max) },
      ]
    : [];

  return (
    <section aria-label="Tóm tắt chi phí" className="grid gap-3 sm:grid-cols-2 sm:gap-4 xl:grid-cols-4">
      <SummaryCard
        title="Tổng chi"
        icon={CircleDollarSignIcon}
        iconClassName="bg-info/10 text-info"
        hint="Chi phí (USD) của mọi lượt gọi model trong khoảng thời gian đã chọn, gồm LLM (model ngôn ngữ agent dùng để chẩn đoán, trả lời) và embedding (model đổi văn bản thành vector để tra cứu)."
        value={formatUsd(totals.cost_usd)}
        bars={costByComponent}
        active={largest(costByComponent)}
        barsLabel="Chi phí theo thành phần"
        note={`${formatCount(totals.calls)} lượt gọi, ${formatCount(totals.failed_calls)} lỗi`}
      />
      <SummaryCard
        title="Chi hôm nay"
        icon={budget.over_budget ? TriangleAlertIcon : CoinsIcon}
        iconClassName={budget.over_budget ? "bg-critical/10 text-critical" : "bg-high/10 text-high"}
        hint="Chi phí của riêng hôm nay. Ngân sách ngày (LLM_DAILY_BUDGET_USD) chỉ là mức để so sánh, vượt cũng không chặn RCA (Root Cause Analysis: agent tìm nguyên nhân gốc của incident)."
        value={formatUsd(budget.today_cost_usd)}
        valueClassName={cn(budget.over_budget && "text-critical")}
        bars={costByDay}
        active={costByDay.length - 1}
        barsLabel="Chi phí theo ngày"
        note={
          budget.today_ratio === null
            ? "Chưa đặt ngân sách ngày"
            : `${budget.over_budget ? "Vượt: " : ""}${formatPercent(budget.today_ratio)} của ${formatUsd(budget.daily_budget_usd)}/ngày`
        }
      />
      <SummaryCard
        title="Tổng token"
        icon={HashIcon}
        iconClassName="bg-success/10 text-success"
        hint="Token là đơn vị chữ mà model đọc và viết (một từ có thể gồm vài token). Token vào là nội dung gửi cho model, token ra là nội dung model trả về. Chi phí được tính theo số token."
        value={formatCount(totalTokens(totals))}
        bars={tokensByComponent}
        active={largest(tokensByComponent)}
        barsLabel="Token theo thành phần"
        note={`Vào ${formatCount(totals.input_tokens)}, ra ${formatCount(totals.output_tokens)}`}
      />
      <SummaryCard
        title="Độ trễ LLM p50"
        icon={TimerIcon}
        iconClassName="bg-warning/10 text-warning"
        hint="Độ trễ là thời gian chờ model trả lời một lượt gọi thành công. p50 là mức giữa: một nửa số lượt nhanh hơn mức này. p90: 90% số lượt nhanh hơn mức này."
        value={latency.count ? formatMs(latency.p50) : "—"}
        bars={latencyBars}
        active={0}
        barsLabel="Độ trễ"
        note={latency.count ? `p90 ${formatMs(latency.p90)}` : "Chưa có lượt gọi thành công"}
      />
    </section>
  );
}
