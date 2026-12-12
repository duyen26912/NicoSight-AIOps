"use client";

// Nút la bàn ở cụm thao tác đầu trang: mở tour riêng của trang đang xem (tour chính mở ở top bar).
import { CompassIcon } from "lucide-react";

import { useProductTour } from "@/components/product-tour";
import { Button } from "@/components/ui/button";
import type { PageTourId } from "@/lib/tour";

export function PageTourButton({ tour }: { tour: PageTourId }) {
  const { start } = useProductTour();
  const label = "Xem hướng dẫn trang này";
  return (
    <Button variant="outline" size="icon-lg" className="bg-card" onClick={() => start(tour)} aria-label={label} title={label}>
      <CompassIcon aria-hidden />
    </Button>
  );
}
