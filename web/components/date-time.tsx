// Giờ hiển thị (dd/mm hh:mm:ss, giờ trình duyệt) kèm tooltip giờ UTC + múi giờ (G6-17): text bằng chứng / log /
// Prometheus thường ghi UTC, nên người đọc cần thấy hai giờ là một thời điểm.
import { dateTimeTitle, formatDateTime } from "@/components/incident-display";

export function DateTime({ iso, className }: { iso: string | null | undefined; className?: string }) {
  if (!iso) return <span className={className}>—</span>;
  return (
    <time dateTime={iso} title={dateTimeTitle(iso)} className={className}>
      {formatDateTime(iso)}
    </time>
  );
}
