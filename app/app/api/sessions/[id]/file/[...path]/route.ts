import fs from "node:fs";
import path from "node:path";
import { Readable } from "node:stream";
import { resolveFile } from "@/lib/server/store";

export const dynamic = "force-dynamic";

const TYPES: Record<string, string> = {
  ".mp4": "video/mp4",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".json": "application/json; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
};

// result.json / annotated.mp4(Range 지원) / keyframes/*.png / summary_ko.txt 등을 내려줌
export async function GET(req: Request, ctx: { params: Promise<{ id: string; path: string[] }> }) {
  const { id, path: rel } = await ctx.params;
  let p: string;
  try {
    p = resolveFile(id, rel.map((r) => decodeURIComponent(r)));
  } catch {
    return new Response("bad path", { status: 400 });
  }
  const ext = path.extname(p).toLowerCase();
  if (!TYPES[ext] || !fs.existsSync(p) || p.endsWith(".pkl")) return new Response("not found", { status: 404 });
  const size = fs.statSync(p).size;
  const range = req.headers.get("range");
  const headers: Record<string, string> = { "Content-Type": TYPES[ext], "Accept-Ranges": "bytes", "Cache-Control": "no-cache" };
  if (range) {
    const m = /bytes=(\d*)-(\d*)/.exec(range);
    const start = m && m[1] ? parseInt(m[1], 10) : 0;
    const end = m && m[2] ? Math.min(parseInt(m[2], 10), size - 1) : size - 1;
    if (start >= size) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${size}` } });
    const stream = fs.createReadStream(p, { start, end });
    return new Response(Readable.toWeb(stream) as ReadableStream, {
      status: 206,
      headers: { ...headers, "Content-Range": `bytes ${start}-${end}/${size}`, "Content-Length": String(end - start + 1) },
    });
  }
  const stream = fs.createReadStream(p);
  return new Response(Readable.toWeb(stream) as ReadableStream, { headers: { ...headers, "Content-Length": String(size) } });
}
