"use client";
import { useCallback, useEffect, useState } from "react";
import type { JobStatus, SessionDetail, SessionSummary } from "./types";

export type Profile = { name: string; initials: string; heightCm: number; distanceM: number; voice: boolean; targetShots: number; minutes: number };

const DEFAULT_PROFILE: Profile = { name: "대훈", initials: "DH", heightCm: 175, distanceM: 4.6, voice: true, targetShots: 15, minutes: 6 };

export function loadProfile(): Profile {
  if (typeof window === "undefined") return DEFAULT_PROFILE;
  try {
    return { ...DEFAULT_PROFILE, ...JSON.parse(localStorage.getItem("abc_profile") || "{}") };
  } catch {
    return DEFAULT_PROFILE;
  }
}

export function saveProfile(p: Partial<Profile>) {
  const next = { ...loadProfile(), ...p };
  localStorage.setItem("abc_profile", JSON.stringify(next));
  return next;
}

export function useProfile() {
  const [p, setP] = useState<Profile>(DEFAULT_PROFILE);
  useEffect(() => setP(loadProfile()), []);
  const update = useCallback((patch: Partial<Profile>) => setP(saveProfile(patch)), []);
  return [p, update] as const;
}

export function useSessions(pollMs = 0) {
  const [data, setData] = useState<SessionSummary[] | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      fetch("/api/sessions", { cache: "no-store" })
        .then((r) => r.json())
        .then((d) => alive && setData(d))
        .catch(() => alive && setData([]));
    load();
    const t = pollMs ? setInterval(load, pollMs) : undefined;
    return () => {
      alive = false;
      if (t) clearInterval(t);
    };
  }, [pollMs]);
  return data;
}

export function useSession(id: string) {
  const [data, setData] = useState<SessionDetail | null | undefined>(undefined);
  useEffect(() => {
    let alive = true;
    fetch(`/api/sessions/${encodeURIComponent(id)}`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => alive && setData(d))
      .catch(() => alive && setData(null));
    return () => {
      alive = false;
    };
  }, [id]);
  return data;
}

export function useJob(id: string, onDone?: (s: JobStatus) => void) {
  const [st, setSt] = useState<JobStatus | null>(null);
  useEffect(() => {
    let alive = true;
    let t: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const r = await fetch(`/api/jobs/${encodeURIComponent(id)}`, { cache: "no-store" });
        const s: JobStatus = await r.json();
        if (!alive) return;
        setSt(s);
        if (s.status === "running" || s.status === "queued") t = setTimeout(tick, 1500);
        else onDone?.(s);
      } catch {
        if (alive) t = setTimeout(tick, 3000);
      }
    };
    tick();
    return () => {
      alive = false;
      clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  return st;
}

export function fileUrl(id: string, rel: string) {
  return `/api/sessions/${encodeURIComponent(id)}/file/${rel.split("/").map(encodeURIComponent).join("/")}`;
}

// 영상 가져오기 → 확인 화면 사이에 선택한 파일을 들고 있는 곳 (SPA 내 이동이라 모듈 변수로 충분)
let pending: { file: File; url: string; source: "upload" | "camera" } | null = null;
export function setPendingVideo(file: File, source: "upload" | "camera" = "upload") {
  if (pending) URL.revokeObjectURL(pending.url);
  pending = { file, url: URL.createObjectURL(file), source };
}
export function getPendingVideo() {
  return pending;
}

export async function startJob(file: File, opts: { heightCm?: number; distanceM?: number; start?: number; end?: number; source?: "upload" | "camera" }) {
  const fd = new FormData();
  fd.append("video", file, file.name || "video.mp4");
  if (opts.heightCm) fd.append("heightCm", String(opts.heightCm));
  if (opts.distanceM) fd.append("distanceM", String(opts.distanceM));
  if (opts.start !== undefined) fd.append("start", String(opts.start));
  if (opts.end !== undefined) fd.append("end", String(opts.end));
  fd.append("source", opts.source || "upload");
  const r = await fetch("/api/jobs", { method: "POST", body: fd });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "업로드 실패");
  return j.id as string;
}
