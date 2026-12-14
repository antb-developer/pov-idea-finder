"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { setStatus, setStatusAndNext } from "@/app/actions";

export const LABELS = { use: "✅ Use", maybe: "🤔 Maybe", skip: "✖ Skip", posted: "📤 Posted" } as const;

/**
 * The four actions. In the list the card simply leaves its tab after a tap (the list refreshes), so the next
 * idea moves up. On an idea's own page, a tap opens the next new idea, or the list when none are left.
 * Tapping the current status again puts the idea back to "new".
 */
export function StatusButtons({ id, status, goNext }: { id: number; status: string; goNext: boolean }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const act = (target: string) =>
    start(async () => {
      const next = status === target ? "new" : target;
      if (!goNext) {
        const r = await setStatus(id, next);
        if (!r.ok) setError(r.error.message);
        return;
      }
      const r = await setStatusAndNext(id, next);
      if (!r.ok) return setError(r.error.message);
      router.push(r.data ? `/idea/${r.data}` : "/");
    });

  return (
    <>
      <div className="status-buttons">
        {(Object.keys(LABELS) as (keyof typeof LABELS)[]).map((s) => (
          <button key={s} className={status === s ? "btn on" : "btn"} disabled={pending} onClick={() => act(s)}>
            {LABELS[s]}
          </button>
        ))}
      </div>
      {error && <p className="error small">{error}</p>}
    </>
  );
}
