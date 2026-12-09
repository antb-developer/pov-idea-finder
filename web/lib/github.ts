import "server-only";
import { github } from "./env";

/** Start the "Refine with Claude" workflow for one request. Throws with a short reason on failure. */
export async function startRefineWorkflow(refinementId: number, fetchImpl: typeof fetch = fetch): Promise<void> {
  const res = await fetchImpl(`https://api.github.com/repos/${github.repo()}/actions/workflows/refine.yml/dispatches`, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${github.token()}`,
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "main", inputs: { refinement_id: String(refinementId) } }),
  });
  if (res.status !== 204) {
    throw new Error(`GitHub answered ${res.status}`);
  }
}
