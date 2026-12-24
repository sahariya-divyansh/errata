"use client";

import dynamic from "next/dynamic";
import { Guard } from "./Guard";
import { useCalm } from "./useCalm";

const StageCanvas = dynamic(() => import("@/scene/StageCanvas"), { ssr: false });

export function Stage({ leaves }: { leaves: number }) {
  const calm = useCalm();
  return (
    <Guard instead={null}>
      <StageCanvas leaves={leaves} calm={calm} />
    </Guard>
  );
}
