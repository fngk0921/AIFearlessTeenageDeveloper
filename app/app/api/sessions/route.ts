import { listSessions } from "@/lib/server/store";

export const dynamic = "force-dynamic";

export async function GET() {
  return Response.json(listSessions());
}
