import "server-only";
import fs from "node:fs";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import type { JobParams, JobStatus, LiveStats, ResultJson, Series, SessionDetail, SessionStatus, SessionSummary } from "@/lib/types";

export const SHOTFORM_DIR = process.env.SHOTFORM_DIR || "/workspace/shotform-demo";
export const RUNS_DIR = path.join(SHOTFORM_DIR, "runs");
export const APP_DIR = process.cwd();
export const DATA_DIR = process.env.ABC_DATA_DIR || path.join(APP_DIR, "data");
const UPLOAD_DIR = path.join(DATA_DIR, "uploads");
const SESS_FILE = path.join(DATA_DIR, "sessions.json");

type SessMeta = {
  id: string;
  title: string;
  label?: string;
  createdAt: string;
  source: "seed" | "upload" | "camera" | "live";
  params?: JobParams;
  video?: string;
  expectedFrames?: number;
  videoSeconds?: number;
  pid?: number;
  canceled?: boolean;
  startedAt?: string;
  renderPid?: number;
};

// 시드(이미 분석된 결과) 표시 이름
const SEED_LABELS: Record<string, string> = {
  "user_0_4.2": "내 쇼츠 0–4.2초",
  user: "내 쇼츠 전체",
  avishah_50_80: "샘플 영상 50–80초",
};

function ensureDirs() {
  fs.mkdirSync(UPLOAD_DIR, { recursive: true });
}

function readMeta(): Record<string, SessMeta> {
  ensureDirs();
  let m: Record<string, SessMeta> = {};
  try {
    m = JSON.parse(fs.readFileSync(SESS_FILE, "utf8"));
  } catch {
    m = {};
  }
  // 기존 runs/ 폴더의 결과를 시드로 등록
  let changed = false;
  if (fs.existsSync(RUNS_DIR)) {
    for (const d of fs.readdirSync(RUNS_DIR)) {
      const rj = path.join(RUNS_DIR, d, "result.json");
      if (!m[d] && fs.existsSync(rj) && fs.existsSync(path.join(RUNS_DIR, d, "live.json"))) {
        const lp = readJson<{ started?: string }>(path.join(RUNS_DIR, d, "live_params.json"));
        m[d] = { id: d, title: "슛폼 교정", label: "실시간 훈련", createdAt: lp?.started ? new Date(lp.started).toISOString() : fs.statSync(rj).mtime.toISOString(), source: "live" };
        changed = true;
      } else if (!m[d] && fs.existsSync(rj)) {
        m[d] = {
          id: d,
          title: "슛폼 교정",
          label: SEED_LABELS[d] || d,
          createdAt: fs.statSync(rj).mtime.toISOString(),
          source: "seed",
        };
        changed = true;
      }
    }
  }
  if (changed) writeMeta(m);
  return m;
}

function writeMeta(m: Record<string, SessMeta>) {
  ensureDirs();
  fs.writeFileSync(SESS_FILE + ".tmp", JSON.stringify(m, null, 1));
  fs.renameSync(SESS_FILE + ".tmp", SESS_FILE);
}

export function safeId(id: string) {
  if (!/^[\w.\-]+$/.test(id) || id.includes("..")) throw new Error("bad id");
  return id;
}

function runDir(id: string) {
  return path.join(RUNS_DIR, safeId(id));
}

function readJson<T>(p: string): T | null {
  try {
    return JSON.parse(fs.readFileSync(p, "utf8")) as T;
  } catch {
    return null;
  }
}

function pidAlive(pid?: number) {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function statusOf(meta: SessMeta): SessionStatus {
  const dir = runDir(meta.id);
  if (meta.canceled) return "canceled";
  const exitF = path.join(dir, "job.exit");
  if (fs.existsSync(exitF)) {
    const code = fs.readFileSync(exitF, "utf8").trim();
    return code === "0" && fs.existsSync(path.join(dir, "result.json")) ? "done" : "failed";
  }
  if (meta.source === "seed" || meta.source === "live") return fs.existsSync(path.join(dir, "result.json")) ? "done" : "failed";
  if (pidAlive(meta.pid)) return "running";
  return meta.pid ? "failed" : "queued";
}

function keyframes(id: string) {
  const kd = path.join(runDir(id), "keyframes");
  const out: Record<number, string[]> = {};
  if (fs.existsSync(kd)) {
    for (const f of fs.readdirSync(kd).sort()) {
      const m = /^shot(\d+)_/.exec(f);
      if (m) (out[+m[1]] ||= []).push(f);
    }
  }
  return Object.entries(out).map(([k, files]) => ({ shot: +k, files }));
}

function summarize(meta: SessMeta, result: ResultJson | null): SessionSummary {
  const status = statusOf(meta);
  const shots = result?.shots?.filter((s) => !s.error) ?? [];
  const s2r = shots.map((s) => s.metrics?.set_to_release_ms?.value).filter((v): v is number => typeof v === "number");
  const kf = status === "done" ? keyframes(meta.id) : [];
  const first = kf[0]?.files.find((f) => f.includes("릴리즈")) ?? kf[0]?.files[0];
  return {
    id: meta.id,
    title: meta.label ? `${meta.title} · ${meta.label}` : meta.title,
    createdAt: meta.createdAt,
    source: meta.source,
    status,
    videoName: result?.meta?.video_name,
    durationS: result?.meta?.duration_s,
    shots: shots.length,
    makes: shots.filter((s) => s.outcome?.result === "make").length,
    avgSetToReleaseS: s2r.length ? s2r.reduce((a, b) => a + b, 0) / s2r.length / 1000 : null,
    thumb: first ? `/api/sessions/${encodeURIComponent(meta.id)}/file/keyframes/${encodeURIComponent(first)}` : undefined,
  };
}

export function listSessions(): SessionSummary[] {
  const m = readMeta();
  return Object.values(m)
    .map((meta) => summarize(meta, readJson<ResultJson>(path.join(runDir(meta.id), "result.json"))))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

export function getSession(id: string): SessionDetail | null {
  const m = readMeta();
  const meta = m[safeId(id)];
  if (!meta) return null;
  const dir = runDir(id);
  const result = statusOf(meta) === "done" ? readJson<ResultJson>(path.join(dir, "result.json")) : null;
  const series = readJson<Series>(path.join(dir, "series.json"));
  let summaryText: string | undefined;
  try {
    summaryText = fs.readFileSync(path.join(dir, "summary_ko.txt"), "utf8");
  } catch {}
  return {
    ...summarize(meta, result),
    result,
    series,
    keyframes: keyframes(id),
    hasVideo: fs.existsSync(path.join(dir, "annotated.mp4")),
    live: readJson<LiveStats>(path.join(dir, "live.json")) ?? undefined,
    rendering: meta.renderPid ? pidAlive(meta.renderPid) : false,
    summaryText,
    params: meta.params,
  };
}

export function resolveFile(id: string, rel: string[]) {
  const dir = runDir(id);
  const p = path.resolve(dir, ...rel);
  if (!p.startsWith(dir + path.sep)) throw new Error("bad path");
  return p;
}

function probe(video: string): { duration: number; fps: number } {
  const r = spawnSync("ffprobe", ["-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate:format=duration", "-of", "json", video], {
    encoding: "utf8",
  });
  try {
    const j = JSON.parse(r.stdout);
    const [a, b] = String(j.streams?.[0]?.r_frame_rate || "30/1").split("/").map(Number);
    let fps = b ? a / b : 30;
    if (!Number.isFinite(fps) || fps <= 0 || fps > 240) fps = 30;
    return { duration: Number(j.format?.duration) || 0, fps };
  } catch {
    return { duration: 0, fps: 30 };
  }
}

export function createJob(file: { name: string; bytes: Buffer }, params: JobParams, source: "upload" | "camera") {
  ensureDirs();
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  const id = `app_${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}_${Math.random().toString(36).slice(2, 6)}`;
  const ext = (path.extname(file.name || "").toLowerCase() || ".mp4").replace(/[^.\w]/g, "") || ".mp4";
  const video = path.join(UPLOAD_DIR, id + ext);
  fs.writeFileSync(video, file.bytes);
  const { duration, fps } = probe(video);
  const start = params.start && params.start > 0 ? params.start : 0;
  const end = params.end && params.end > start ? Math.min(params.end, duration || params.end) : duration;
  const videoSeconds = Math.max(0.5, (end || duration || 5) - start);
  const args: string[] = [];
  if (params.heightCm) args.push("--shooter-height-cm", String(params.heightCm));
  if (params.distanceM) args.push("--shot-distance-m", String(params.distanceM));
  if (start > 0) args.push("--start", String(start));
  if (params.end && params.end > start) args.push("--end", String(params.end));
  const dir = runDir(id);
  fs.mkdirSync(dir, { recursive: true });
  const child = spawn(path.join(APP_DIR, "backend", "run_job.sh"), [dir, video, ...args], {
    detached: true,
    stdio: "ignore",
    env: { ...process.env, SHOTFORM_DIR },
  });
  child.unref();
  const m = readMeta();
  m[id] = {
    id,
    title: "슛폼 교정",
    createdAt: now.toISOString(),
    source,
    params,
    video,
    pid: child.pid,
    expectedFrames: Math.round(videoSeconds * fps),
    videoSeconds,
    startedAt: now.toISOString(),
  };
  writeMeta(m);
  return id;
}

export function cancelJob(id: string) {
  const m = readMeta();
  const meta = m[safeId(id)];
  if (!meta) return false;
  if (meta.pid && pidAlive(meta.pid)) {
    try {
      process.kill(-meta.pid, "SIGTERM"); // 프로세스 그룹 전체(analyze.py 포함)
    } catch {
      try {
        process.kill(meta.pid, "SIGTERM");
      } catch {}
    }
  }
  meta.canceled = true;
  writeMeta(m);
  return true;
}

export function deleteSession(id: string) {
  const m = readMeta();
  const meta = m[safeId(id)];
  if (!meta || meta.source === "seed") return false;
  cancelJob(id);
  fs.rmSync(runDir(id), { recursive: true, force: true });
  if (meta.video) fs.rmSync(meta.video, { force: true });
  delete m[id];
  writeMeta(m);
  return true;
}

export function jobStatus(id: string): JobStatus | null {
  const m = readMeta();
  const meta = m[safeId(id)];
  if (!meta) return null;
  const status = statusOf(meta);
  const dir = runDir(id);
  let log = "";
  try {
    log = fs.readFileSync(path.join(dir, "job.log"), "utf8");
  } catch {}
  const lines = log.split("\n").filter(Boolean);
  const elapsedS = (Date.now() - new Date(meta.startedAt || meta.createdAt).getTime()) / 1000;
  // 진행률 추정: 로그 단계 + CPU 추론 속도(영상 1초당 약 6.7초) 기반 시간 보간
  const expectSec = (meta.videoSeconds || 5) * 6.7;
  let progress = 0.03;
  let stage = "영상 준비 중";
  const has = (s: string) => log.includes(s);
  if (has("[1/3]")) {
    const m2 = [...log.matchAll(/\[extract\] (\d+) frames/g)].pop();
    const byLog = m2 && meta.expectedFrames ? +m2[1] / meta.expectedFrames : 0;
    const byTime = Math.min(0.95, elapsedS / expectSec);
    progress = 0.05 + 0.6 * Math.max(byLog, byTime);
    stage = "영상에서 슛 장면 찾는 중";
  }
  if (has("[extract] done") || has("[2/3]")) {
    progress = 0.68;
    stage = "슛 장면을 나누는 중";
  }
  if (has("[2b]")) {
    progress = 0.74;
    stage = "손·발 관절 움직임 확인 중";
  }
  if (has("[3/3]")) {
    progress = 0.86;
    stage = "분석 영상 만드는 중";
  }
  if (has("[series]")) {
    progress = 0.96;
    stage = "결과 정리 중";
  }
  let shots: number | undefined;
  let error: string | undefined;
  if (status === "done") {
    progress = 1;
    stage = "분석 완료";
    const r = readJson<ResultJson>(path.join(dir, "result.json"));
    shots = r?.shots?.filter((s) => !s.error).length ?? 0;
  } else if (status === "failed") {
    stage = "분석 실패";
    const errLine = [...lines].reverse().find((l) => /Error|error|Traceback|실패/.test(l));
    error = errLine || "분석 프로세스가 중단됐어요.";
  } else if (status === "canceled") {
    stage = "분석 취소됨";
  }
  return { id, status, progress, stage, elapsedS, error, shots, logTail: lines.slice(-6) };
}

/** 실시간 세션: 주석 영상은 요청 시에만 렌더 (shotform-demo/live/render_live.py) */
export function startRender(id: string) {
  const m = readMeta();
  const meta = m[safeId(id)];
  if (!meta || meta.source !== "live") return false;
  if (meta.renderPid && pidAlive(meta.renderPid)) return true;
  const dir = runDir(id);
  const out = fs.openSync(path.join(dir, "render.log"), "a");
  const child = spawn(path.join(SHOTFORM_DIR, "venv", "bin", "python"), ["-u", path.join(SHOTFORM_DIR, "live", "render_live.py"), dir], {
    detached: true,
    stdio: ["ignore", out, out],
    cwd: SHOTFORM_DIR,
  });
  child.unref();
  meta.renderPid = child.pid;
  writeMeta(m);
  return true;
}
