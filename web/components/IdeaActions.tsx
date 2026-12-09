"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import { refine, saveNotes, setStatus, applyDraft } from "@/app/actions";
import { type Copyable, copyForClaude } from "@/lib/copy";
import type { RefineDraft } from "@/lib/ideas";

type Ref = {
  id: number;
  request: string;
  status: "pending" | "done" | "error";
  result: RefineDraft | null;
  error: string | null;
  created_at: string;
};

const LABELS = { use: "✅ Use", maybe: "🤔 Maybe", skip: "✖ Skip", posted: "📤 Posted" } as const;

export function IdeaActions(props: {
  id: number;
  status: string;
  notes: string;
  copyIdea: Copyable;
  refinements: Ref[];
}) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [notes, setNotes] = useState(props.notes);
  const [ask, setAsk] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const waiting = props.refinements.some((r) => r.status === "pending");

  // While Claude works, look for the answer every 20 seconds.
  useEffect(() => {
    if (!waiting) return;
    const t = setInterval(() => router.refresh(), 20000);
    return () => clearInterval(t);
  }, [waiting, router]);

  const act = (fn: () => Promise<{ ok: boolean; error?: { message: string } }>, done?: string) =>
    start(async () => {
      const r = await fn();
      setMessage(r.ok ? (done ?? null) : (r.error?.message ?? "Failed."));
    });

  const copy = async () => {
    // Save the notes first, so what is copied matches what is stored.
    if (notes !== props.notes) await saveNotes(props.id, notes);
    const text = copyForClaude({ ...props.copyIdea, owner_notes: notes });
    try {
      await navigator.clipboard.writeText(text);
      setMessage("Copied. Paste it into your Claude project chat.");
    } catch {
      setMessage("Your browser blocked copying. Long-press the text below instead.");
    }
  };

  return (
    <>
      <div className="status-buttons">
        {(Object.keys(LABELS) as (keyof typeof LABELS)[]).map((s) => (
          <button
            key={s}
            className={props.status === s ? "btn on" : "btn"}
            disabled={pending}
            onClick={() => act(() => setStatus(props.id, props.status === s ? "new" : s))}
          >
            {LABELS[s]}
          </button>
        ))}
      </div>

      <div className="card stack">
        <strong>My notes</strong>
        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Your thoughts on this idea" />
        <div className="row">
          <button className="btn" disabled={pending || notes === props.notes} onClick={() => act(() => saveNotes(props.id, notes), "Notes saved.")}>
            Save notes
          </button>
          <button className="btn" disabled={pending} onClick={copy}>
            📋 Copy for Claude
          </button>
        </div>
      </div>

      <div className="card stack">
        <strong>Refine with Claude</strong>
        <span className="small muted">Say what to change. Claude uses the article and your notes, and never invents quotes.</span>
        <textarea value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="e.g. Make it about discipline, not money. Shorter hook." />
        <button
          className="btn primary"
          disabled={pending || ask.trim().length < 3 || waiting}
          onClick={() =>
            start(async () => {
              if (notes !== props.notes) await saveNotes(props.id, notes);
              const r = await refine(props.id, ask);
              if (!r.ok) return setMessage(r.error.message);
              setAsk("");
              setMessage(
                r.data.started
                  ? "Sent to Claude. The new draft appears here in a few minutes, and Telegram pings you."
                  : "Saved, but GitHub did not start the job. It will run with tomorrow's daily run.",
              );
            })
          }
        >
          {waiting ? "Claude is working…" : "✨ Refine with Claude"}
        </button>
        {props.refinements.map((r) => (
          <div key={r.id} className={`refinement ${r.status}`}>
            <span className="small muted">
              You asked: “{r.request}” · {r.created_at.slice(0, 16).replace("T", " ")} UTC
            </span>
            {r.status === "pending" && <p className="small">Waiting for Claude…</p>}
            {r.status === "error" && <p className="error small">{r.error}</p>}
            {r.status === "done" && r.result && (
              <div className="stack">
                <p className="hook">{r.result.hook}</p>
                <p className="most">Most people think {r.result.most_people}</p>
                <p className="shift">{r.result.shift_line}</p>
                {r.result.quote && (
                  <p className="quote">
                    “{r.result.quote}” <span className="credit">— {r.result.speaker}</span>
                  </p>
                )}
                <p className="caption">{r.result.caption}</p>
                <p className="small ok-text">Claude: {r.result.note_to_owner}</p>
                <button className="btn" disabled={pending} onClick={() => act(() => applyDraft(r.id), "Draft applied to the idea.")}>
                  Use this draft
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      {message && <p className="small">{message}</p>}
      <details className="small muted">
        <summary>Text that “Copy for Claude” copies</summary>
        <pre style={{ whiteSpace: "pre-wrap" }}>{copyForClaude({ ...props.copyIdea, owner_notes: notes })}</pre>
      </details>
    </>
  );
}
