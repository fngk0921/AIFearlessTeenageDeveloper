"use client";
/** 실시간(라이브) 슛 분석 클라이언트: 카메라 프레임을 WebSocket 으로 서버에 보내고 이벤트를 받는다. */

export type Correction = { rank?: number; area?: string; message: string };
export type LiveFeedback = {
  type: "feedback";
  n: number;
  t_release: number;
  outcome: "make" | "miss" | "unknown" | string;
  correction?: Correction | null;
  good?: { label: string; judgment: string }[];
  metrics?: { elbow_release_deg?: number | null; set_to_release_ms?: number | null; knee_min_deg?: number | null };
  server_latency_s?: number | null;
  client_latency_s?: number;
  timing_ms?: Record<string, number>;
  error?: string;
};
export type LiveOverlay = { type: "overlay"; t: number; w: number; h: number; kp?: number[][]; ball?: number[]; lag: number; q: number };
export type LiveEvent =
  | { type: "session"; sid: string; fps: number }
  | { type: "ready"; sid: string }
  | { type: "shot"; n: number; t_release: number; outcome: string; pending: number }
  | LiveFeedback
  | LiveOverlay
  | { type: "tracking"; state: "ok" | "weak" | "lost"; t: number }
  | { type: "ignored"; t: number; reason: string }
  | { type: "finishing"; sid: string }
  | { type: "final"; sid: string; shots: number; detected: number; ignored: number }
  | { type: "error"; message: string };

export function liveWsUrl() {
  const env = process.env.NEXT_PUBLIC_LIVE_WS;
  if (env) return env;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  // next start(:3000)로 직접 열었을 때는 프록시(:8080)로
  const host = location.port === "3000" ? `${location.hostname}:8080` : location.host;
  return `${proto}://${host}/live/ws`;
}

export const OUTCOME_KO: Record<string, string> = { make: "성공", miss: "실패", unknown: "결과 확인 어려움" };

export class LiveClient {
  ws: WebSocket | null = null;
  sid: string | null = null;
  fps = 20;
  longSide = 640;
  quality = 0.7;
  t0 = 0;
  sent = 0;
  skipped = 0;
  private timer: ReturnType<typeof setInterval> | null = null;
  private vfc: number | null = null;
  private nextT = 0;
  private busy = false;
  private canvas: HTMLCanvasElement | null = null;
  private video: HTMLVideoElement | null = null;
  private finalResolve: ((e: { sid: string; shots: number }) => void) | null = null;

  constructor(private onEvent: (e: LiveEvent) => void) {}

  /** 연결 + 세션 시작. 서버가 모델 준비를 마치면(ready) resolve */
  connect(params: { heightCm?: number; distanceM?: number; targetShots?: number }, timeoutMs = 15000): Promise<string> {
    return new Promise((resolve, reject) => {
      let done = false;
      const fail = (msg: string) => {
        if (!done) {
          done = true;
          reject(new Error(msg));
        }
      };
      const to = setTimeout(() => fail("실시간 분석 서버 응답이 없어요."), timeoutMs);
      let ws: WebSocket;
      try {
        ws = new WebSocket(liveWsUrl());
      } catch {
        clearTimeout(to);
        return fail("실시간 분석 서버에 연결할 수 없어요.");
      }
      ws.binaryType = "arraybuffer";
      this.ws = ws;
      ws.onopen = () => ws.send(JSON.stringify({ type: "start", fps: this.fps, ...params }));
      ws.onerror = () => {
        clearTimeout(to);
        fail("실시간 분석 서버에 연결할 수 없어요.");
      };
      ws.onclose = () => {
        this.stopFrames();
        if (!done) {
          clearTimeout(to);
          fail("실시간 분석 서버 연결이 끊겼어요.");
        }
      };
      ws.onmessage = (m) => {
        let e: LiveEvent;
        try {
          e = JSON.parse(m.data as string);
        } catch {
          return;
        }
        if (e.type === "session") {
          this.sid = e.sid;
          this.fps = e.fps || this.fps;
        }
        if (e.type === "ready" && !done) {
          done = true;
          clearTimeout(to);
          resolve(e.sid);
        }
        if (e.type === "error" && !done) {
          clearTimeout(to);
          fail(e.message);
          return;
        }
        if (e.type === "feedback") e.client_latency_s = Math.round((this.now() - e.t_release) * 10) / 10;
        if (e.type === "final" && this.finalResolve) this.finalResolve({ sid: e.sid, shots: e.shots });
        this.onEvent(e);
      };
    });
  }

  now() {
    return (performance.now() - this.t0) / 1000;
  }

  /** 프레임 전송 시작(처음 호출 시 세션 시계 0) */
  startFrames(video: HTMLVideoElement) {
    this.video = video;
    if (!this.t0) {
      this.t0 = performance.now();
      (window as unknown as { __abcLiveT0?: number }).__abcLiveT0 = this.t0; // E2E 지연 측정용
    }
    if (!this.canvas) this.canvas = document.createElement("canvas");
    this.stopFrames();
    this.nextT = 0;
    if ("requestVideoFrameCallback" in HTMLVideoElement.prototype) {
      // 카메라 프레임마다 호출 → 실제 촬영 시각(captureTime)으로 타임스탬프 (setInterval 지터 제거)
      const onFrame = (now: number, md: VideoFrameCallbackMetadata) => {
        const cap = typeof md.captureTime === "number" && md.captureTime > 0 ? md.captureTime : now;
        const t = (cap - this.t0) / 1000;
        const step = 1 / this.fps;
        if (t >= this.nextT - step * 0.35 && this.tick(t)) this.nextT = Math.max(this.nextT + step, t);
        this.vfc = video.requestVideoFrameCallback(onFrame);
      };
      this.vfc = video.requestVideoFrameCallback(onFrame);
    } else {
      this.timer = setInterval(() => this.tick(this.now()), 1000 / this.fps);
    }
  }

  stopFrames() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    if (this.vfc !== null && this.video) this.video.cancelVideoFrameCallback(this.vfc);
    this.vfc = null;
  }

  pause() {
    this.stopFrames();
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "pause" }));
  }

  resume(video: HTMLVideoElement) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type: "resume" }));
    this.startFrames(video);
  }

  private tick(t: number): boolean {
    const ws = this.ws;
    const v = this.video;
    const c = this.canvas;
    if (!ws || ws.readyState !== WebSocket.OPEN || !v || !c || !v.videoWidth) return false;
    if (this.busy || ws.bufferedAmount > 1_500_000) {
      this.skipped++;
      return false;
    }
    this.busy = true;
    const sc = this.longSide / Math.max(v.videoWidth, v.videoHeight);
    const w = Math.round((v.videoWidth * sc) / 2) * 2;
    const h = Math.round((v.videoHeight * sc) / 2) * 2;
    if (c.width !== w || c.height !== h) {
      c.width = w;
      c.height = h;
    }
    c.getContext("2d")!.drawImage(v, 0, 0, w, h);
    c.toBlob(
      async (b) => {
        try {
          if (b && ws.readyState === WebSocket.OPEN) {
            const jpg = new Uint8Array(await b.arrayBuffer());
            const buf = new Uint8Array(8 + jpg.length);
            new DataView(buf.buffer).setFloat64(0, t, true);
            buf.set(jpg, 8);
            ws.send(buf);
            this.sent++;
          }
        } finally {
          this.busy = false;
        }
      },
      "image/jpeg",
      this.quality,
    );
    return true;
  }

  /** 세션 종료 → 서버가 남은 슛을 처리하고 결과를 저장하면 resolve */
  end(timeoutMs = 90000): Promise<{ sid: string; shots: number }> {
    this.stopFrames();
    return new Promise((resolve, reject) => {
      const ws = this.ws;
      if (!ws || ws.readyState !== WebSocket.OPEN) return reject(new Error("연결이 끊겼어요."));
      const to = setTimeout(() => reject(new Error("결과 정리가 너무 오래 걸려요.")), timeoutMs);
      this.finalResolve = (e) => {
        clearTimeout(to);
        resolve(e);
      };
      ws.send(JSON.stringify({ type: "end" }));
    });
  }

  close() {
    this.stopFrames();
    try {
      this.ws?.close();
    } catch {}
    this.ws = null;
  }
}

/** 한국어 음성 안내 (브라우저 SpeechSynthesis) */
export function speakKo(text: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  // 슛 간격(3–4초)보다 길게 쌓이지 않도록: 대기 중인 안내가 있으면 비우고 최신 것만
  if (window.speechSynthesis.pending) window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "ko-KR";
  u.rate = 1.05;
  const v = window.speechSynthesis.getVoices().find((x) => x.lang?.toLowerCase().startsWith("ko"));
  if (v) u.voice = v;
  window.speechSynthesis.speak(u);
}

export function shortCorrection(msg?: string) {
  if (!msg) return "";
  const s = msg.replace(/\([^)]*\)/g, "").replace(/\s+/g, " ").trim();
  const parts = s.split(/(?<=[.!?])\s+/);
  return parts[0].length < 28 && parts[1] ? `${parts[0]} ${parts[1]}` : parts[0];
}

/** 음성 안내 한 줄(짧게, 슛 간격 3–4초 안에 끝나도록): "3번째 슛 성공, 볼 정렬·올리기" — 자세한 내용은 카드에 */
export function voiceLine(e: LiveFeedback) {
  const o = e.outcome === "make" || e.outcome === "miss" ? ` ${OUTCOME_KO[e.outcome]}` : "";
  const head = `${e.n}번째 슛${o}`;
  if (e.error) return `${head}, 자세 판단 어려움`;
  if (!e.correction) return `${head}, 지금 폼 유지`;
  const area = (e.correction.area || "").replace(/\([^)]*\)/g, "").trim();
  return area ? `${head}, ${area}` : `${head}. ${shortCorrection(e.correction.message)}`;
}
