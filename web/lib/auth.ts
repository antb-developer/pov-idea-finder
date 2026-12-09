import "server-only";
import { redirect } from "next/navigation";
import { env } from "./env";
import { supabaseServer } from "./supabase";

/** The signed-in admin's email, or null. Checks the session with Supabase, not just the cookie. */
export async function adminEmail(): Promise<string | null> {
  const supabase = await supabaseServer();
  const { data } = await supabase.auth.getUser();
  const email = data.user?.email?.toLowerCase() ?? null;
  return email && email === env.adminEmail() ? email : null;
}

/** For pages: send anyone who is not the admin to the sign-in page. */
export async function requireAdmin(): Promise<string> {
  const email = await adminEmail();
  if (!email) redirect("/login");
  return email;
}
