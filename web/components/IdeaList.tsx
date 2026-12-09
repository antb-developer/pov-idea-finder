import Link from "next/link";
import type { IdeaCard } from "@/lib/ideas";

export function IdeaList({ items }: { items: IdeaCard[] }) {
  if (items.length === 0) return <p className="empty">Nothing here.</p>;
  return (
    <ul className="list">
      {items.map((d) => (
        <li key={d.id}>
          <Link href={`/idea/${d.id}`} className="card idea">
            <span className="small muted">
              {d.kind === "direct" ? "💬 Quote" : "🔄 Shift"} · {"★".repeat(d.score)} · {d.source} · {d.idea_date}
              {d.sensitive && <span className="badge warn">sensitive</span>}
              {d.has_notes && <span className="badge">notes</span>}
            </span>
            <span className="title">{d.headline}</span>
            {d.quote && (
              <p className="quote">
                “{d.quote}” <span className="credit">— {d.speaker}</span>
              </p>
            )}
            <p className="most">Most people think {d.most_people}</p>
            <p className="shift">{d.shift_line}</p>
          </Link>
        </li>
      ))}
    </ul>
  );
}
