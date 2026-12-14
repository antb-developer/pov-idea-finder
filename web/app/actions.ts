"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";
import { adminEmail } from "@/lib/auth";
import { db } from "@/lib/db";
import { startRefineWorkflow } from "@/lib/github";
import * as ideas from "@/lib/ideas";
import { fail, ok, type Result } from "@/lib/result";

const Id = z.number().int().positive();
const Status = z.enum(ideas.STATUSES);

/** Every action: admin check, input validation, database call, a uniform result. */
async function run<T>(fn: () => Promise<T>): Promise<Result<T>> {
  if (!(await adminEmail())) return fail("unauthorised", "Sign in again.");
  try {
    const data = await fn();
    revalidatePath("/", "layout");
    return ok(data);
  } catch (e) {
    if (e instanceof z.ZodError) return fail("invalid", e.issues[0]?.message ?? "Invalid input.");
    if (e instanceof ideas.IdeaError) return fail(e.code, e.message);
    console.error(e);
    return fail("server", "Something went wrong; nothing was changed.");
  }
}

export async function setStatus(id: number, status: string) {
  return run(() => ideas.setStatus(db(), Id.parse(id), Status.parse(status)));
}

/** Set the status, then say which idea to open next (null = none left, go back to the list). */
export async function setStatusAndNext(id: number, status: string) {
  return run(async () => {
    const ideaId = Id.parse(id);
    await ideas.setStatus(db(), ideaId, Status.parse(status));
    return ideas.nextNewIdea(db(), ideaId);
  });
}

export async function saveNotes(id: number, notes: string) {
  return run(() => ideas.saveNotes(db(), Id.parse(id), z.string().trim().max(4000).parse(notes)));
}

export async function refine(id: number, request: string) {
  return run(async () => {
    const ask = z.string().trim().min(3, "Tell Claude what to change.").max(2000).parse(request);
    const refinementId = await ideas.requestRefinement(db(), Id.parse(id), ask);
    try {
      await startRefineWorkflow(refinementId);
    } catch (e) {
      console.error(e);
      // Left pending: the next daily run picks it up. Say so instead of failing silently.
      return { refinementId, started: false };
    }
    return { refinementId, started: true };
  });
}

export async function applyDraft(refinementId: number) {
  return run(() => ideas.applyRefinement(db(), Id.parse(refinementId)));
}
