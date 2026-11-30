import { startRender } from "@/lib/server/store";

export const dynamic = "force-dynamic";

// 실시간 세션의 주석 영상 렌더 시작 (요청 시에만)
export async function POST(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  try {
    return Response.json({ ok: startRender(id) });
  } catch {
    return Response.json({ ok: false }, { status: 400 });
  }
}
