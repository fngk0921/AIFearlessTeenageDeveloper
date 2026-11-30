import type { Shot, SessionSummary } from "./types";

const DOW = ["일", "월", "화", "수", "목", "금", "토"];

export function krDate(iso: string, withDow = false) {
  const d = new Date(iso);
  const s = `${d.getMonth() + 1}월 ${d.getDate()}일`;
  return withDow ? `${s} ${DOW[d.getDay()]}요일` : s;
}

export function mmss(sec: number) {
  const s = Math.max(0, Math.round(sec));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function mss(sec: number) {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function fmtNum(v: number | string | null | undefined, digits = 1) {
  if (v === null || v === undefined) return "판단 불가";
  if (typeof v === "string") return v;
  if (!Number.isFinite(v)) return "판단 불가";
  const r = Math.abs(v) >= 100 ? Math.round(v) : Number(v.toFixed(digits));
  return String(r);
}

export function unitKo(u: string) {
  if (u === "deg") return "°";
  if (u === "% of height") return "%(키 대비)";
  if (u === "m/s^2") return "m/s²";
  return u;
}

export function sessionValue(s: SessionSummary) {
  return `${s.shots}회`;
}

export function sessionDetail(s: SessionSummary) {
  const d = krDate(s.createdAt);
  if (s.status === "running" || s.status === "queued") return `${d} · 분석 중`;
  if (s.status === "failed") return `${d} · 분석 실패`;
  if (s.status === "canceled") return `${d} · 분석 취소`;
  return `${d} · ${s.shots}회 분석`;
}

export const STATUS_KO: Record<string, string> = {
  measured: "측정",
  inferred: "추정",
  projected: "2D 투영",
  unreliable: "신뢰 낮음",
  unavailable: "판단 불가",
};

/** 슛 단계 키프레임: analyze.py render() 가 만드는 6장 */
export const PHASES = [
  { key: "dip_start", label: "준비", file: "1_딥시작" },
  { key: "dip_bottom", label: "상승", file: "3_하체최저점" },
  { key: "release", label: "릴리스", file: "5_릴리즈" },
  { key: "follow", label: "마무리", file: "6_팔로스루" },
] as const;

export function correctionsOf(shot?: Shot) {
  return shot?.coach?.corrections ?? [];
}
