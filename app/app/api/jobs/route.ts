import { createJob } from "@/lib/server/store";

export const dynamic = "force-dynamic";

function num(v: FormDataEntryValue | null) {
  if (v === null || v === "") return undefined;
  const n = Number(v);
  return Number.isFinite(n) ? n : undefined;
}

// multipart: video(File), heightCm, distanceM, start, end, source(upload|camera)
export async function POST(req: Request) {
  const fd = await req.formData();
  const file = fd.get("video");
  if (!(file instanceof File) || file.size === 0) return Response.json({ error: "video 파일이 필요해요" }, { status: 400 });
  if (file.size > 500 * 1024 * 1024) return Response.json({ error: "영상이 너무 커요(500MB 이하)" }, { status: 413 });
  const params = { heightCm: num(fd.get("heightCm")), distanceM: num(fd.get("distanceM")), start: num(fd.get("start")), end: num(fd.get("end")) };
  const source = fd.get("source") === "camera" ? "camera" : "upload";
  const id = createJob({ name: file.name, bytes: Buffer.from(await file.arrayBuffer()) }, params, source);
  return Response.json({ id });
}
