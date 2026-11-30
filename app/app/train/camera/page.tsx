"use client";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ActionBrand } from "@/components/ui";
import { G } from "@/lib/gradients";
import { startJob, useProfile } from "@/lib/client";
import { mmss } from "@/lib/format";
import { LiveClient, OUTCOME_KO, shortCorrection, speakKo, voiceLine, type LiveEvent, type LiveFeedback, type LiveOverlay } from "@/lib/live";

type Phase = "ready" | "connecting" | "countdown" | "live" | "paused" | "confirmEnd" | "finishing" | "error" | "recording" | "uploading";

/** 가로 화면(874×402). 세로로 들고 있으면 90° 돌려서 보여줌 */
function Landscape({ children }: { children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const [tf, setTf] = useState<{ s: number; rot: boolean }>({ s: 0.45, rot: true });
  useLayoutEffect(() => {
    const fit = () => {
      const el = box.current?.parentElement;
      if (!el) return;
      const w = el.clientWidth;
      const h = el.clientHeight;
      const rot = h > w;
      const s = rot ? Math.min(h / 874, w / 402) : Math.min(w / 874, h / 402);
      setTf({ s, rot });
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);
  return (
    <div className="absolute inset-0 overflow-hidden bg-[#0e0d0b]">
      <div
        ref={box}
        className="absolute left-1/2 top-1/2 h-[402px] w-[874px] overflow-hidden"
        style={{ transform: `translate(-50%,-50%) ${tf.rot ? "rotate(90deg)" : ""} scale(${tf.s})` }}
      >
        {children}
      </div>
    </div>
  );
}

/** Figma '훈련 대화상자' (21:948 일시 정지 / 21:1076 종료 확인) */
function Dialog({ title, body, left, right, children }: { title: string; body: string; left?: { label: string; onClick: () => void }; right?: { label: string; onClick: () => void }; children?: React.ReactNode }) {
  return (
    <>
      <div className="absolute left-0 top-0 h-[402px] w-[874px] bg-[rgba(17,16,15,0.55)]" />
      <div className="absolute left-[251px] top-[104px] flex w-[372px] flex-col items-center gap-[12px] rounded-[24px] bg-[#252321] px-[20px] py-[24px]">
        <p className="whitespace-nowrap font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#fffaf2]">{title}</p>
        <p className="text-center font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#c7c0b6]">{body}</p>
        {children}
        {(left || right) && (
          <div className="flex items-center gap-[8px]">
            {left && (
              <button onClick={left.onClick} className="flex h-[54px] w-[125px] cursor-pointer items-center justify-center rounded-[999px] border border-[#dedbd4] bg-white font-kr text-[15px] font-bold tracking-[-0.12px] text-[#191816]">
                {left.label}
              </button>
            )}
            {right && (
              <button onClick={right.onClick} className="flex h-[54px] w-[125px] cursor-pointer items-center justify-center rounded-[999px] bg-[#fffaf2] font-kr text-[15px] font-bold tracking-[-0.12px] text-[#191816]">
                {right.label}
              </button>
            )}
          </div>
        )}
      </div>
    </>
  );
}

const SKEL = [[5, 7], [7, 9], [6, 8], [8, 10], [5, 6], [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16]];

/** Figma 21:869 촬영 준비 · 21:885 카운트다운 · 21:900 가로 진행 · 21:943 일시 정지 · 21:1071 종료 확인 · 21:1085 관절 추적 저하 */
export default function Camera() {
  const router = useRouter();
  const [p, update] = useProfile();
  const [phase, setPhase] = useState<Phase>("ready");
  const [count, setCount] = useState(5);
  const [sec, setSec] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [hasCam, setHasCam] = useState(false);
  const [shotsDetected, setShotsDetected] = useState(0);
  const [feedbacks, setFeedbacks] = useState<LiveFeedback[]>([]);
  const [pendingN, setPendingN] = useState<number | null>(null);
  const [tracking, setTracking] = useState<"ok" | "weak" | "lost">("ok");
  const [guide, setGuide] = useState(false);
  const [lag, setLag] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const overlay = useRef<HTMLCanvasElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const live = useRef<LiveClient | null>(null);
  const lastOv = useRef<{ o: LiveOverlay; at: number } | null>(null);
  const voiceRef = useRef(p.voice);
  const lastTrackVoice = useRef(0);
  const rec = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);

  useEffect(() => {
    voiceRef.current = p.voice;
  }, [p.voice]);

  useEffect(() => {
    let alive = true;
    if (!navigator.mediaDevices?.getUserMedia) {
      router.replace("/train/camera/permission");
      return;
    }
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 20, max: 30 } }, audio: false })
      .then((s) => {
        if (!alive) return s.getTracks().forEach((t) => t.stop());
        stream.current = s;
        if (video.current) video.current.srcObject = s;
        setHasCam(true);
      })
      .catch(() => router.replace("/train/camera/permission"));
    return () => {
      alive = false;
      stream.current?.getTracks().forEach((t) => t.stop());
      live.current?.close();
      window.speechSynthesis?.cancel();
    };
  }, [router]);

  const onEvent = useCallback((e: LiveEvent) => {
    if (e.type === "overlay") {
      lastOv.current = { o: e, at: performance.now() };
      setLag(e.lag);
    } else if (e.type === "shot") {
      setShotsDetected((n) => Math.max(n, e.n));
      setPendingN(e.n);
    } else if (e.type === "feedback") {
      setFeedbacks((f) => [...f.filter((x) => x.n !== e.n), e].sort((a, b) => a.n - b.n));
      setPendingN((n) => (n === e.n ? null : n));
      if (voiceRef.current) {
        speakKo(voiceLine(e));
      }
    } else if (e.type === "tracking") {
      setTracking(e.state);
      if (e.state !== "ok" && voiceRef.current && performance.now() - lastTrackVoice.current > 12000) {
        lastTrackVoice.current = performance.now();
        speakKo("전신이 화면에 들어오도록 카메라 위치를 확인해 주세요.");
      }
    }
  }, []);

  // 오버레이(관절/공) 그리기
  useEffect(() => {
    if (phase !== "live") return;
    let raf = 0;
    const draw = () => {
      const c = overlay.current;
      const ctx = c?.getContext("2d");
      if (c && ctx) {
        ctx.clearRect(0, 0, c.width, c.height);
        const L = lastOv.current;
        if (L && performance.now() - L.at < 600) {
          const { o } = L;
          const s = Math.max(874 / o.w, 402 / o.h);
          const ox = (874 - o.w * s) / 2;
          const oy = (402 - o.h * s) / 2;
          const P = (x: number, y: number) => [x * s + ox, y * s + oy] as const;
          if (o.kp) {
            ctx.lineWidth = 3;
            ctx.strokeStyle = "rgba(239,106,56,0.95)";
            ctx.lineCap = "round";
            for (const [a, b] of SKEL) {
              const A = o.kp[a];
              const B = o.kp[b];
              if (A[2] > 0.3 && B[2] > 0.3) {
                ctx.beginPath();
                ctx.moveTo(...P(A[0], A[1]));
                ctx.lineTo(...P(B[0], B[1]));
                ctx.stroke();
              }
            }
            ctx.fillStyle = "#fffaf2";
            for (let j = 5; j < 17; j++) {
              const K = o.kp[j];
              if (K[2] > 0.3) {
                ctx.beginPath();
                ctx.arc(...P(K[0], K[1]), 3.5, 0, Math.PI * 2);
                ctx.fill();
              }
            }
          }
          if (o.ball) {
            const [x1, y1, x2, y2] = o.ball;
            const [cx, cy] = P((x1 + x2) / 2, (y1 + y2) / 2);
            ctx.strokeStyle = "#ef6a38";
            ctx.lineWidth = 2.5;
            ctx.beginPath();
            ctx.arc(cx, cy, Math.max(8, ((x2 - x1) * s) / 2 + 3), 0, Math.PI * 2);
            ctx.stroke();
          }
        }
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [phase]);

  const begin = async () => {
    setErr(null);
    setPhase("connecting");
    const lc = new LiveClient(onEvent);
    live.current = lc;
    try {
      await lc.connect({ heightCm: p.heightCm, distanceM: p.distanceM, targetShots: p.targetShots });
      setCount(5);
      setPhase("countdown");
    } catch (e) {
      lc.close();
      live.current = null;
      setErr(e instanceof Error ? e.message : "연결 실패");
      setPhase("error");
    }
  };

  useEffect(() => {
    if (phase === "countdown") {
      if (count === 0) {
        if (video.current) live.current?.startFrames(video.current);
        setSec(0);
        setPhase("live");
        if (voiceRef.current) speakKo("훈련을 시작해요. 슛을 쏘면 자동으로 분석해요.");
        return;
      }
      const t = setTimeout(() => setCount((c) => c - 1), 1000);
      return () => clearTimeout(t);
    }
    if (phase === "live" || phase === "recording") {
      const t = setInterval(() => setSec((x) => x + 1), 1000);
      return () => clearInterval(t);
    }
  }, [phase, count]);

  const pause = () => {
    live.current?.pause();
    setPhase("paused");
  };
  const resume = () => {
    if (video.current) live.current?.resume(video.current);
    setPhase("live");
  };
  const finish = async () => {
    setPhase("finishing");
    try {
      const r = await live.current!.end();
      live.current?.close();
      router.replace(`/result/${encodeURIComponent(r.sid)}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "결과 저장 실패");
      setPhase("error");
    }
  };

  // ---- 대체 경로: 실시간 서버가 없을 때 녹화 후 업로드 분석
  const startRecording = () => {
    if (!stream.current) return;
    const mime = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9", "video/webm"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
    const r = new MediaRecorder(stream.current, mime ? { mimeType: mime, videoBitsPerSecond: 8_000_000 } : undefined);
    chunks.current = [];
    r.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
    r.start(1000);
    rec.current = r;
    setSec(0);
    setPhase("recording");
  };
  const stopRecording = async () => {
    const r = rec.current;
    if (!r) return;
    setPhase("uploading");
    await new Promise<void>((res) => {
      r.onstop = () => res();
      r.stop();
    });
    const type = r.mimeType || "video/webm";
    const file = new File(chunks.current, `camera_${Date.now()}.${type.includes("mp4") ? "mp4" : "webm"}`, { type });
    try {
      const id = await startJob(file, { heightCm: p.heightCm, distanceM: p.distanceM, source: "camera" });
      router.replace(`/analyzing/${encodeURIComponent(id)}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "업로드 실패");
      setPhase("error");
    }
  };

  const analyzed = feedbacks.length;
  const latest = feedbacks[feedbacks.length - 1];
  const s2r = latest?.metrics?.set_to_release_ms;
  const isLive = phase === "live" || phase === "paused" || phase === "confirmEnd" || phase === "finishing";
  const weak = tracking !== "ok" && phase === "live";
  const outcomeTone = (o: string) => (o === "make" ? "bg-[#ef6a38] text-[#191816]" : o === "miss" ? "bg-[#fffaf2] text-[#191816]" : "bg-[#3a3734] text-[#c7c0b6]");

  return (
    <Landscape>
      <video ref={video} autoPlay playsInline muted data-testid="camera-video" className="absolute inset-0 size-full bg-[#161513] object-cover" />
      {!hasCam && <img alt="" src="/figma/imgAbc-7119b095.png" className="absolute left-0 top-[-58px] h-[492px] w-[874px] object-cover opacity-30" />}
      <canvas ref={overlay} width={874} height={402} className="pointer-events-none absolute inset-0 size-full" />
      <div className="absolute left-0 top-0 h-[402px] w-[271px] bg-gradient-to-r from-[rgba(14,13,11,0.96)] via-[rgba(14,13,11,0.73)] via-[65%] to-[rgba(14,13,11,0)]" />
      <div className="absolute left-[641px] top-0 h-[402px] w-[233px] bg-gradient-to-r from-[rgba(14,13,11,0)] to-[rgba(14,13,11,0.8)]" />
      {(!isLive || guide) && phase !== "recording" && phase !== "uploading" && <img alt="" src="/figma/img1-c8067275.svg" className="absolute inset-0 size-full" />}

      {/* ---------- 21:869 촬영 준비 ---------- */}
      {(phase === "ready" || phase === "connecting" || phase === "error") && (
        <>
          <button aria-label="닫기" onClick={() => router.back()} className="absolute left-[44px] top-[25px] flex size-[44px] cursor-pointer items-center justify-center rounded-[999px] bg-[#252321]">
            <img alt="" src="/figma/imgIconClose-1213e091.svg" className="size-[21px]" />
          </button>
          <div className="absolute left-[44px] top-[100px] flex w-[200px] flex-col gap-[8px]">
            <p className="font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#fffaf2]">슛폼 교정</p>
            <p className="font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#c7c0b6]">
              폰을 앞쪽 대각선에 거치하고 발끝부터 공·골대까지 담아 주세요. 슛을 쏘면 자동으로 분석해요.
            </p>
          </div>
          <ActionBrand
            label={phase === "connecting" ? "연결 중…" : "훈련 시작"}
            className="absolute left-[679px] top-[305px] w-[147px]"
            onClick={phase === "connecting" ? undefined : begin}
          />
        </>
      )}

      {/* ---------- 21:885 카운트다운 ---------- */}
      {phase === "countdown" && (
        <>
          <div className="absolute left-0 top-0 h-[402px] w-[874px] bg-[rgba(17,16,15,0.45)]" />
          <div className="absolute left-[366px] top-[101px] flex size-[142px] items-center justify-center rounded-[999px] bg-[rgba(37,35,33,0.57)]">
            <p className="font-geist text-[76px] font-light leading-[74px] tracking-[-4.56px] text-[#fffaf2]">{count}</p>
          </div>
          <p className="absolute left-0 top-[263px] w-[874px] text-center font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#fffaf2]">잠시 뒤 훈련이 시작돼요</p>
          <button
            aria-label="닫기"
            onClick={() => {
              live.current?.close();
              setPhase("ready");
            }}
            className="absolute left-[44px] top-[25px] flex size-[44px] cursor-pointer items-center justify-center rounded-[999px] bg-[#252321]"
          >
            <img alt="" src="/figma/imgIconClose-1213e091.svg" className="size-[21px]" />
          </button>
        </>
      )}

      {/* ---------- 21:900 가로 진행 / 21:1085 관절 추적 저하 ---------- */}
      {(isLive || phase === "recording" || phase === "uploading") && (
        <>
          <div className="absolute left-[44px] top-[25px] flex h-[37px] items-center gap-[8px] rounded-[999px] bg-[rgba(37,35,33,0.84)] px-[12px]" data-testid="live-pill">
            <img alt="" src="/figma/img2-bec0d446.svg" className={`size-[7px] ${phase === "live" || phase === "recording" ? "animate-pulse" : "opacity-40"}`} />
            <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#fffaf2]">
              {phase === "paused" || phase === "confirmEnd" ? "일시 정지" : phase === "finishing" ? "정리 중" : phase === "uploading" ? "업로드 중" : "녹화 중"}
            </p>
            <p className="font-geist text-[16px] font-medium leading-[20px] tracking-[-0.208px] text-[#fffaf2]">{mmss(sec)}</p>
          </div>
          <div className="absolute left-[44px] top-[84px] flex flex-col gap-[8px]">
            <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#fffaf2]">슛폼 교정</p>
            <p className="font-geist text-[76px] font-light leading-[74px] tracking-[-4.56px] text-[#fffaf2]" data-testid="live-count">
              {phase === "recording" || phase === "uploading" ? "—" : String(analyzed).padStart(2, "0")}
            </p>
            <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#c7c0b6]">
              / {p.targetShots}회 · {phase === "recording" || phase === "uploading" ? "종료 후 분석" : "분석된 슛"}
            </p>
            <div className="flex flex-col gap-[4px] font-medium">
              <p className="font-kr text-[13px] leading-[19px] tracking-[-0.13px] text-[#c7c0b6]">{weak ? "상태" : "셋→릴리스"}</p>
              <p className="font-kr text-[26px] leading-[30px] tracking-[-0.78px] text-[#fffaf2]">
                {weak ? "확인 필요" : <span className="font-geist">{s2r != null ? `${(s2r / 1000).toFixed(2)}s` : "—"}</span>}
              </p>
            </div>
          </div>

          {/* 코칭 큐 (21:929) */}
          {phase !== "recording" && phase !== "uploading" && !weak && (latest || pendingN) && (
            <div className="absolute left-[640px] top-[120px] flex w-[200px] flex-col gap-[8px] rounded-[20px] p-[12px]" style={{ backgroundImage: G.liveCoach }} data-testid="coach-card">
              {pendingN && (!latest || pendingN > latest.n) ? (
                <p className="flex items-center gap-[6px] font-kr text-[12px] font-medium leading-[18px] text-[#fffaf2]">
                  <span className="inline-block size-[10px] animate-spin rounded-full border-2 border-[#ef6a38] border-t-transparent" />
                  {pendingN}번째 슛 감지 · 분석 중…
                </p>
              ) : null}
              {latest && (
                <>
                  <div className="flex items-center justify-between">
                    <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#fffaf2]">코칭 포인트 · {latest.n}번째</p>
                    <span className={`rounded-[999px] px-[8px] py-[1px] font-kr text-[11px] font-bold ${outcomeTone(latest.outcome)}`}>{OUTCOME_KO[latest.outcome] ?? "—"}</span>
                  </div>
                  {latest.correction?.area && <p className="font-kr text-[12px] font-medium text-[#ef6a38]">{latest.correction.area}</p>}
                  <p className="line-clamp-4 font-kr text-[14px] font-normal leading-[21px] tracking-[-0.165px] text-[#c7c0b6]">
                    {latest.error ? "이번 슛은 자세를 판단하기 어려웠어요." : latest.correction ? shortCorrection(latest.correction.message) : "크게 고칠 점이 보이지 않아요. 지금 폼을 유지하세요."}
                  </p>
                  <p className="font-geist text-[11px] text-[#8f877c]">릴리스 후 {latest.client_latency_s ?? latest.server_latency_s ?? "—"}s 피드백</p>
                </>
              )}
            </div>
          )}

          {/* 추적 상태 (21:1100) */}
          {weak && (
            <div className="absolute left-[640px] top-[139px] flex w-[184px] flex-col gap-[8px] rounded-[20px] bg-[#252321] p-[12px]" data-testid="tracking-card">
              <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#fffaf2]">{tracking === "lost" ? "사람이 보이지 않아요" : "관절 추적이 약해요"}</p>
              <p className="font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#c7c0b6]">전신이 화면에 들어오도록 카메라 위치를 확인해요.</p>
              <button
                onClick={() => {
                  setGuide(true);
                  setTimeout(() => setGuide(false), 4000);
                }}
                className="flex h-[54px] w-[134px] cursor-pointer items-center justify-center rounded-[999px] bg-[#fffaf2] font-kr text-[15px] font-bold text-[#191816]"
              >
                구도 확인
              </button>
            </div>
          )}

          {phase === "live" && lag > 1.5 && (
            <p className="absolute left-[640px] top-[84px] font-kr text-[12px] text-[#f98b59]">처리 지연 {lag.toFixed(1)}초</p>
          )}

          {/* 훈련 조작 (21:1105) */}
          <div className="absolute left-[44px] top-[320px] flex items-center gap-[12px]">
            <button aria-label="음성 안내" onClick={() => update({ voice: !p.voice })} className={`flex size-[44px] cursor-pointer items-center justify-center rounded-[999px] bg-[#252321] ${p.voice ? "" : "opacity-40"}`}>
              <img alt="" src="/figma/imgIconSpeaker-52519e0d.svg" className="size-[21px]" />
            </button>
            <button
              aria-label={phase === "paused" ? "이어서 훈련" : "일시 정지"}
              onClick={() => (phase === "live" ? pause() : phase === "paused" ? resume() : phase === "recording" ? rec.current?.pause() : undefined)}
              className="flex size-[54px] cursor-pointer items-center justify-center rounded-[999px] bg-[#fffaf2]"
            >
              {phase === "paused" ? <img alt="" src="/figma/imgIconLucidePlay-2cec0b95.svg" className="size-[21px]" /> : <img alt="" src="/figma/imgGroup-87928e1b.svg" className="h-[16px] w-[12px]" />}
            </button>
            <button
              aria-label="훈련 종료"
              onClick={() => (phase === "recording" ? stopRecording() : phase === "live" || phase === "paused" ? (live.current?.pause(), setPhase("confirmEnd")) : undefined)}
              className="flex size-[44px] cursor-pointer items-center justify-center rounded-[999px] bg-[#252321]"
            >
              <img alt="" src="/figma/imgGroup1-bde98f0b.svg" className="size-[10px]" />
            </button>
          </div>
        </>
      )}

      {/* ---------- 21:943 일시 정지 ---------- */}
      {phase === "paused" && (
        <Dialog title="일시 정지" body="훈련을 이어가거나 종료할 수 있어요." left={{ label: "훈련 종료", onClick: () => setPhase("confirmEnd") }} right={{ label: "이어서 훈련", onClick: resume }} />
      )}
      {/* ---------- 21:1071 종료 확인 ---------- */}
      {phase === "confirmEnd" && (
        <Dialog title="훈련을 끝낼까요?" body="지금까지 기록한 슛으로 결과를 만들어요." left={{ label: "계속 훈련", onClick: resume }} right={{ label: "훈련 종료", onClick: finish }} />
      )}
      {phase === "finishing" && (
        <Dialog title="결과를 정리하고 있어요" body={`감지한 슛 ${shotsDetected}개 · 분석 완료 ${analyzed}개`}>
          <span className="inline-block size-[22px] animate-spin rounded-full border-[3px] border-[#ef6a38] border-t-transparent" />
        </Dialog>
      )}
      {phase === "error" && (
        <Dialog
          title="실시간 분석을 못 했어요"
          body={`${err ?? ""} 녹화한 뒤 분석할 수도 있어요.`}
          left={{ label: "닫기", onClick: () => setPhase("ready") }}
          right={{ label: "녹화 후 분석", onClick: startRecording }}
        />
      )}
      <div className="absolute left-[361px] top-[393px] h-[4px] w-[152px] rounded-[2px] bg-[#fffaf2]" />
    </Landscape>
  );
}
