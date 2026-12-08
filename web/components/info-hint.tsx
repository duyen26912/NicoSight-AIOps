// Nút ⓘ cạnh tiêu đề thẻ KPI: rê chuột, bấm hoặc chạm đều mở lời giải thích.
import { InfoIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export function InfoHint({ title, children, className }: { title: string; children: ReactNode; className?: string }) {
  return (
    <Popover>
      <PopoverTrigger
        openOnHover
        delay={100}
        aria-label={`Giải thích: ${title}`}
        className={cn(
          "inline-flex size-6 shrink-0 items-center justify-center rounded-full text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
          className,
        )}
      >
        <InfoIcon className="size-4" aria-hidden />
      </PopoverTrigger>
      {/* Luôn mở xuống dưới, mép trái thẳng nút ⓘ và trải sang phải; sát mép màn hình thì chỉ dịch ngang. */}
      <PopoverContent align="start" side="bottom" collisionAvoidance={{ side: "none", align: "shift" }} className="w-72 rounded-xl p-3 text-sm leading-relaxed">
        {children}
      </PopoverContent>
    </Popover>
  );
}
