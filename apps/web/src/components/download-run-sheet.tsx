"use client";

import { Download } from "lucide-react";
import { Button } from "@/components/ui";
import { designCsv, downloadText, slug } from "@/lib/design-csv";
import type { GeneratedDesign } from "@/lib/doe-types";

export function DownloadRunSheet({ design, responses, name }: { design: GeneratedDesign; responses: string[]; name: string }) {
  return (
    <Button onClick={() => downloadText(`${slug(name)}-run-sheet.csv`, designCsv(design, responses))}>
      <Download className="h-4 w-4" /> Download run sheet
    </Button>
  );
}
