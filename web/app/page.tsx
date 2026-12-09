import Link from "next/link";
import { IdeaList } from "@/components/IdeaList";
import { Nav } from "@/components/Nav";
import { requireAdmin } from "@/lib/auth";
import { db } from "@/lib/db";
import { STATUSES, listIdeas, recentDays, type Status } from "@/lib/ideas";

export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<{ status?: string; day?: string }> };

export default async function Home({ searchParams }: Props) {
  await requireAdmin();
  const q = await searchParams;
  const status: Status = (STATUSES as readonly string[]).includes(q.status ?? "") ? (q.status as Status) : "new";
  const days = await recentDays(db());
  // "New" opens on the latest day; the saved lists show every day.
  const day = q.day && /^\d{4}-\d{2}-\d{2}$/.test(q.day) ? q.day : status === "new" ? days[0]?.day : undefined;
  const items = await listIdeas(db(), { date: day, status });
  const base = status === "new" ? "/?" : `/?status=${status}&`;
  return (
    <>
      <Nav active={status} />
      <main>
        <div className="filters">
          {status !== "new" && (
            <Link href={base.slice(0, -1)} className={day ? "chip" : "chip active"}>
              All days
            </Link>
          )}
          {days.map((d) => (
            <Link key={d.day} href={`${base}day=${d.day}`} className={d.day === day ? "chip active" : "chip"}>
              {d.day.slice(5)} · {status === "new" ? d.fresh : d.ideas}
            </Link>
          ))}
        </div>
        <IdeaList items={items} />
      </main>
    </>
  );
}
