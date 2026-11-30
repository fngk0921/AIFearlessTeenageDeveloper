import { cancelJob, jobStatus } from "@/lib/server/store";

export const dynamic = "force-dynamic";

export async function GET(_req: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  try {
    const s = jobStatus(id);
    if (!s) return Response.json({ error: "not found" }, { status: 404 });
    return Response.json(s);
  } catch {
    return Response.json({ error: "bad id" }, { status: 400 });
  }
}

export async function DELETE(_req: Request, ctx: { params: Promise<{ id: string }> }) {
  const { id } = await ctx.params;
  try {
    return Response.json({ ok: cancelJob(id) });
  } catch {
    return Response.json({ error: "bad id" }, { status: 400 });
  }
}
