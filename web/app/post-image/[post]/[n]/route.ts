import { adminEmail } from "@/lib/auth";
import { db } from "@/lib/db";
import { postImage } from "@/lib/posts";

export const dynamic = "force-dynamic";

/** One rendered image. Admin only. ?download=1 saves it as a file instead of showing it. */
export async function GET(request: Request, { params }: { params: Promise<{ post: string; n: string }> }) {
  if (!(await adminEmail())) return new Response("Sign in again.", { status: 401 });
  const { post, n } = await params;
  const postId = Number(post);
  const index = Number(n);
  if (!Number.isSafeInteger(postId) || postId <= 0 || !Number.isInteger(index) || index < 1 || index > 10) {
    return new Response("Not found", { status: 404 });
  }
  const image = await postImage(db(), postId, index);
  if (!image) return new Response("Not found", { status: 404 });
  const download = new URL(request.url).searchParams.has("download");
  return new Response(new Uint8Array(image.png), {
    headers: {
      "Content-Type": "image/png",
      "Cache-Control": "private, max-age=3600",
      "Content-Disposition": `${download ? "attachment" : "inline"}; filename="pov-${image.ideaId}-${postId}-${index}.png"`,
    },
  });
}
