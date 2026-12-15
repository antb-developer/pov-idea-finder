"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import { approvePost, setStatusAndNext } from "@/app/actions";
import { type Format, MAX_LINE_WORDS, wordCount } from "@/lib/posts";

type Draft = { hook: string; most_people: string; shift_line: string; caption: string; hashtags: string[] };
type Post = {
  id: number;
  format: Format;
  caption: string;
  hashtags: string[];
  status: "pending" | "done" | "error";
  error: string | null;
  images: number;
  created_at: string;
};

const NAMES: Record<Format, string> = { slides: "Slides (3)", single: "Single post" };

function Line(props: { label: string; value: string; onChange: (v: string) => void; prefix?: string }) {
  const n = wordCount(props.value);
  return (
    <label className="stack">
      <span className="small muted">
        {props.label} · <span className={n > MAX_LINE_WORDS ? "error" : ""}>{n}/{MAX_LINE_WORDS} words</span>
      </span>
      {props.prefix && <span className="small">{props.prefix}</span>}
      <input value={props.value} onChange={(e) => props.onChange(e.target.value)} />
    </label>
  );
}

export function MakePost(props: {
  ideaId: number;
  quote: string | null;
  speaker: string | null;
  speakerRole: string | null;
  status: string;
  recommended: { format: Format; reason: string };
  draft: Draft;
  posts: Post[];
}) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [format, setFormat] = useState<Format>(props.recommended.format);
  const [d, setD] = useState({ ...props.draft, hashtags: props.draft.hashtags.join(" ") });
  const [message, setMessage] = useState<string | null>(null);
  const drawing = props.posts.some((p) => p.status === "pending");
  const set = (k: keyof typeof d) => (v: string) => setD({ ...d, [k]: v });

  useEffect(() => {
    if (!drawing) return;
    const t = setInterval(() => router.refresh(), 15000);
    return () => clearInterval(t);
  }, [drawing, router]);

  const tags = d.hashtags.split(/[\s,]+/).map((t) => t.replace(/^#/, "")).filter(Boolean);
  const lines = format === "slides" ? [d.hook, d.shift_line] : [d.most_people, d.shift_line];
  const tooLong = lines.some((l) => wordCount(l) === 0 || wordCount(l) > MAX_LINE_WORDS);

  const approve = () =>
    start(async () => {
      const r = await approvePost(props.ideaId, {
        format, hook: d.hook, most_people: d.most_people, shift_line: d.shift_line, caption: d.caption, hashtags: tags,
      });
      if (!r.ok) return setMessage(r.error.message);
      setMessage(r.data.started ? "Approved. The images are being drawn; they appear below in a minute or two." : "Saved, but GitHub did not start the job.");
      router.refresh();
    });

  // The owner posts by hand, so the panel only learns about it from this button.
  const markUsed = () =>
    start(async () => {
      const r = await setStatusAndNext(props.ideaId, "posted");
      if (!r.ok) return setMessage(r.error.message);
      router.push(r.data ? `/idea/${r.data}` : "/");
    });

  const copyCaption = async (p: Post) => {
    const text = `${p.caption}\n\n${p.hashtags.map((h) => `#${h}`).join(" ")}`.trim();
    try {
      await navigator.clipboard.writeText(text);
      setMessage("Caption copied.");
    } catch {
      setMessage("Your browser blocked copying.");
    }
  };

  return (
    <>
      <div className="card stack">
        <strong>1. Format</strong>
        <div className="status-buttons two">
          {(["slides", "single"] as Format[]).map((f) => (
            <button
              key={f}
              className={format === f ? "btn on" : "btn"}
              disabled={f === "slides" && !props.quote}
              onClick={() => setFormat(f)}
            >
              {NAMES[f]}
              {props.recommended.format === f ? " ★" : ""}
            </button>
          ))}
        </div>
        <span className="small muted">★ Recommended: {props.recommended.reason}</span>
      </div>

      <div className="card stack">
        <strong>2. Text</strong>
        <span className="small muted">Put {"{braces}"} around words to make them yellow.</span>
        {format === "slides" ? (
          <>
            <Line label="Slide 1 · hook (white)" value={d.hook} onChange={set("hook")} />
            <Line label="Slide 2 · shift (yellow)" value={d.shift_line} onChange={set("shift_line")} />
            <span className="small muted">Slide 3 · quote (verified, cannot be edited)</span>
            <p className="quote">
              “{props.quote}” <span className="credit">— {props.speaker}{props.speakerRole ? `, ${props.speakerRole}` : ""}</span>
            </p>
          </>
        ) : (
          <>
            <Line label="Belief (grey)" prefix="Most people think…" value={d.most_people} onChange={set("most_people")} />
            <span className="small muted">— SHIFT YOUR POV —</span>
            <Line label="Shift (white)" value={d.shift_line} onChange={set("shift_line")} />
          </>
        )}
        <label className="stack">
          <span className="small muted">Caption</span>
          <textarea value={d.caption} onChange={(e) => set("caption")(e.target.value)} />
        </label>
        <label className="stack">
          <span className="small muted">Hashtags (space separated)</span>
          <input value={d.hashtags} onChange={(e) => set("hashtags")(e.target.value)} />
        </label>
      </div>

      <button className="btn primary" disabled={pending || tooLong || drawing} onClick={approve}>
        {drawing ? "Drawing…" : "✅ Approve & make images"}
      </button>
      <span className="small muted">Images are drawn only after you approve. Nothing is ever posted for you.</span>
      {message && <p className="small">{message}</p>}

      {props.posts.map((p) => (
        <div key={p.id} className={`card stack refinement ${p.status}`}>
          <span className="small muted">
            {NAMES[p.format]} · approved {p.created_at.slice(0, 16).replace("T", " ")} UTC
          </span>
          {p.status === "pending" && <p className="small">Drawing your images…</p>}
          {p.status === "error" && <p className="error small">{p.error}</p>}
          {p.status === "done" && (
            <>
              <div className="images">
                {Array.from({ length: p.images }, (_, i) => i + 1).map((n) => (
                  <a key={n} href={`/post-image/${p.id}/${n}?download=1`} className="image">
                    <img src={`/post-image/${p.id}/${n}`} alt={`Image ${n}`} />
                    <span className="small">⬇ Download {p.images > 1 ? n : ""}</span>
                  </a>
                ))}
              </div>
              <button className="btn" onClick={() => copyCaption(p)}>
                📋 Copy caption + hashtags
              </button>
              {props.status === "posted" ? (
                <span className="small muted">✓ Marked as used.</span>
              ) : (
                <button className="btn primary" disabled={pending} onClick={markUsed}>
                  ✅ I posted this
                </button>
              )}
            </>
          )}
        </div>
      ))}
    </>
  );
}
