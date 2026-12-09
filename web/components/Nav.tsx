import Link from "next/link";
import { signOut } from "@/app/login/actions";

const TABS = [
  { href: "/", label: "New", key: "new" },
  { href: "/?status=use", label: "Use", key: "use" },
  { href: "/?status=maybe", label: "Maybe", key: "maybe" },
  { href: "/?status=posted", label: "Posted", key: "posted" },
  { href: "/?status=skip", label: "Skipped", key: "skip" },
] as const;

export function Nav({ active }: { active: string }) {
  return (
    <header className="nav">
      <div className="nav-top">
        <strong>
          shift.your.<span style={{ color: "var(--accent-ink)" }}>pov</span> ideas
        </strong>
        <span />
        <form action={signOut}>
          <button className="link small">Sign out</button>
        </form>
      </div>
      <nav className="tabs">
        {TABS.map((t) => (
          <Link key={t.key} href={t.href} className={t.key === active ? "tab active" : "tab"}>
            {t.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
