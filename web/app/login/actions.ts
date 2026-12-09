"use server";

import { redirect } from "next/navigation";
import { z } from "zod";
import { env } from "@/lib/env";
import { supabaseServer } from "@/lib/supabase";

const Form = z.object({ email: z.string().trim().email(), password: z.string().min(1) });

export async function signIn(_: string | null, form: FormData): Promise<string | null> {
  const parsed = Form.safeParse({ email: form.get("email"), password: form.get("password") });
  if (!parsed.success) return "Enter your email and password.";
  if (parsed.data.email.toLowerCase() !== env.adminEmail()) return "This account cannot use the panel.";
  const supabase = await supabaseServer();
  const { error } = await supabase.auth.signInWithPassword(parsed.data);
  if (error) return "Wrong email or password.";
  redirect("/");
}

export async function signOut() {
  const supabase = await supabaseServer();
  await supabase.auth.signOut();
  redirect("/login");
}
