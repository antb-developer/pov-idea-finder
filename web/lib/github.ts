import "server-only";
import { github } from "./env";

/** Start one of the repository's workflows on main. Throws with a short reason on failure. */
export async function startWorkflow(
  workflow: "refine.yml" | "render.yml",
  inputs: Record<string, string>,
  fetchImpl: typeof fetch = fetch,
): Promise<void> {
  const res = await fetchImpl(`https://api.github.com/repos/${github.repo()}/actions/workflows/${workflow}/dispatches`, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${github.token()}`,
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "main", inputs }),
  });
  if (res.status !== 204) {
    throw new Error(`GitHub answered ${res.status}`);
  }
}

export const startRefineWorkflow = (refinementId: number) =>
  startWorkflow("refine.yml", { refinement_id: String(refinementId) });

export const startRenderWorkflow = (postId: number) => startWorkflow("render.yml", { post_id: String(postId) });
