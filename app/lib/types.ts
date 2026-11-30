// result.json (shotform-demo analyze.py) 의 필요한 부분만 타입으로 표현

export type Metric = {
  label: string;
  value: number | null;
  unit: string;
  status?: string; // measured | inferred | projected | unreliable | unavailable
  confidence?: number;
  note?: string;
  plus_minus?: number | null;
};

export type CoachItem = {
  label: string;
  value: number | string | null;
  unit: string;
  judgment: string;
  reliability: string; // 측정 | 추정 | 판단 불가 | 신뢰낮음 ...
  note?: string;
  realtime?: boolean;
};

export type Coach = {
  view: string;
  intended_view?: string;
  groups: Record<string, CoachItem[]>;
  realtime: CoachItem[];
  corrections: { rank: number; area: string; message: string }[];
  timeline_s: Record<string, number>;
  constants: Record<string, number>;
};

export type Shot = {
  shot: number;
  shooter_track_id?: number;
  shooting_hand?: string;
  view?: string;
  times_s?: Record<string, number>;
  frames?: Record<string, number>;
  release_status?: string;
  outcome?: { result?: string; confidence?: number; detail?: string; note?: string };
  metrics?: Record<string, Metric>;
  notes?: string[];
  coach?: Coach;
  error?: string;
};

export type ResultJson = {
  meta: {
    video_name: string;
    W: number;
    H: number;
    fps: number;
    duration_s: number;
    height_cm: number;
    height_assumed: boolean;
    extract_sec?: number;
    extract_sec_per_video_sec?: number;
    models?: Record<string, string>;
    segments_s?: number[][];
  };
  shots: Shot[];
  rejected_candidates?: { t: number; reason: string }[];
};

export type Series = {
  fps: number;
  shots: ({ t: number[]; elbow_deg: (number | null)[]; elbow_conf: (number | null)[]; knee_deg: (number | null)[]; knee_conf: (number | null)[] } | null)[];
};

export type SessionStatus = "queued" | "running" | "done" | "failed" | "canceled";

export type SessionSummary = {
  id: string;
  title: string;
  createdAt: string; // ISO
  source: "seed" | "upload" | "camera" | "live";
  status: SessionStatus;
  videoName?: string;
  durationS?: number;
  shots: number;
  makes: number;
  avgSetToReleaseS: number | null;
  thumb?: string;
};

export type LiveStats = {
  frames: number;
  dropped: number;
  duration_s: number;
  proc_ms_mean: number | null;
  shots: { n: number; t_release: number; outcome: string; status: string; server_latency_s?: number; timing_ms?: Record<string, number> }[];
  ignored: { t: number; reason: string }[];
};

export type SessionDetail = SessionSummary & {
  live?: LiveStats;
  rendering?: boolean;
  result: ResultJson | null;
  series: Series | null;
  keyframes: { shot: number; files: string[] }[];
  hasVideo: boolean;
  summaryText?: string;
  params?: JobParams;
};

export type JobParams = {
  heightCm?: number;
  distanceM?: number;
  start?: number;
  end?: number;
};

export type JobStatus = {
  id: string;
  status: SessionStatus;
  progress: number; // 0..1
  stage: string;
  elapsedS: number;
  error?: string;
  shots?: number;
  logTail?: string[];
};
