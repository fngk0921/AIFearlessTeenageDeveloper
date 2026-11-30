"use client";
import Link from "next/link";
import { use, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { ActionButton, Chip, InfoCard, PageTitle, PlayButton, SectionTitle, Toast } from "@/components/ui";
import { CoachRow, ListCard, MetricRow } from "@/components/Metrics";
import { G } from "@/lib/gradients";
import { fileUrl, useSession } from "@/lib/client";
import { mss } from "@/lib/format";

const MAIN_METRICS = ["dip_total_ms", "set_to_release_ms", "total_shot_ms", "release_height_cm", "elbow_angle_release_deg", "knee_angle_min_deg", "release_angle_phys_deg", "entry_angle_deg"];

/** Figma 'Results / 슛폼 교정' (22:886) — 실제 result.json 값으로 채움 */
export default function Result({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const s = useSession(id);
  const [sel, setSel] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [cur, setCur] = useState(0);
  const [dur, setDur] = useState(0);
  const [toast, setToast] = useState<string | null>(null);
  const video = useRef<HTMLVideoElement>(null);

  const shots = useMemo(() => (s?.result?.shots ?? []).filter((x) => !x.error), [s]);
  const shot = shots[sel];
  const t0 = s?.result?.meta?.segments_s?.[0]?.[0] ?? 0;
  const kf = s?.keyframes.find((k) => k.shot === shot?.shot);
  const poster = kf ? fileUrl(id, `keyframes/${kf.files.find((f) => f.includes("릴리즈")) ?? kf.files[0]}`) : undefined;

  useEffect(() => {
    if (s && s.status !== "done") router.replace(`/analyzing/${encodeURIComponent(id)}`);
  }, [s, id, router]);

  const seekShot = (i: number) => {
    setSel(i);
    const ts = shots[i]?.times_s;
    const v = video.current;
    if (v && ts) {
      v.currentTime = Math.max(0, (ts.dip_start ?? ts.release ?? 0) - t0 - 0.5);
      setCur(v.currentTime);
    }
  };

  if (s === undefined) return <Screen back>{null}</Screen>;
  if (s === null)
    return (
      <Screen back>
        <p className="pt-[40px] font-kr text-[15px] text-[#66635d]">기록을 찾지 못했어요.</p>
      </Screen>
    );

  const coach = shot?.coach;
  const corr = coach?.corrections ?? [];
  const avg = s.avgSetToReleaseS;
  const durS = s.result?.meta?.duration_s ?? 0;
  const outcome = shot?.outcome?.result === "make" ? "성공" : shot?.outcome?.result === "miss" ? "실패" : "판단 불가";

  return (
    <Screen
      back
      share
      onBack={() => router.push("/history")}
      onShare={async () => {
        const url = location.href;
        try {
          if (navigator.share) await navigator.share({ title: "ABC 슛폼 분석", url });
          else {
            await navigator.clipboard.writeText(url);
            setToast("링크를 복사했어요");
            setTimeout(() => setToast(null), 1800);
          }
        } catch {}
      }}
      bottom={
        <ActionButton
          label="기록 저장"
          onClick={() => {
            setToast("훈련 기록에 저장됐어요");
            setTimeout(() => router.push("/history"), 900);
          }}
        />
      }
      bottomHeight={54}
    >
      <Toast msg={toast} />
      <div className="flex flex-col gap-[24px]">
        <PageTitle eyebrow={`슛폼 교정 · ${Math.floor(durS / 60)}분 ${String(Math.round(durS % 60)).padStart(2, "0")}초 영상`} title="슛폼 분석" />
        {/* 세션 요약 (그레인 패널) */}
        <div className="relative h-[110px] w-full overflow-hidden rounded-[24px]">
          <div className="absolute inset-0" style={{ backgroundImage: G.resultSummary }} />
          <div className="absolute inset-x-[18px] top-[15px] flex h-[80px] items-center justify-between">
            <div className="flex flex-col gap-[4px]">
              <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#c7c0b6]">분석한 슛</p>
              <p className="font-geist text-[52px] font-light leading-[53px] tracking-[-2.34px] text-[#fffaf2]" data-testid="shot-count">
                {shots.length}
              </p>
            </div>
            <div className="flex flex-col gap-[4px] font-medium">
              <p className="font-kr text-[13px] leading-[19px] tracking-[-0.13px] text-[#c7c0b6]">평균 셋→릴리스</p>
              <p className="font-geist text-[26px] leading-[30px] tracking-[-0.78px] text-[#fffaf2]">{avg !== null ? `${avg.toFixed(2)}s` : "판단 불가"}</p>
            </div>
          </div>
        </div>
        {/* 분석 영상 + 슛 선택 */}
        <div className="flex flex-col gap-[12px]">
          <div className="relative h-[197px] w-full overflow-hidden rounded-[24px] bg-[#161513]">
            {s.hasVideo ? (
              <video
                ref={video}
                src={fileUrl(id, "annotated.mp4")}
                poster={poster}
                playsInline
                muted
                preload="metadata"
                className="absolute inset-0 size-full object-contain"
                onLoadedMetadata={(e) => setDur(e.currentTarget.duration)}
                onTimeUpdate={(e) => setCur(e.currentTarget.currentTime)}
                onPlay={() => setPlaying(true)}
                onPause={() => setPlaying(false)}
                onClick={() => video.current?.pause()}
              />
            ) : (
              poster && <img alt="" src={poster} className="absolute inset-0 size-full object-contain" />
            )}
            {!s.hasVideo && s.source === "live" && <RenderVideo id={id} initial={!!s.rendering} />}
            {!playing && s.hasVideo && <PlayButton onClick={() => video.current?.play()} />}
            <div className="absolute bottom-[15px] right-[22px] flex h-[29px] items-center rounded-[999px] bg-[rgba(22,21,19,0.86)] px-[12px]">
              <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#fffaf2]">
                {mss(cur)} / {mss(dur || durS)}
              </p>
            </div>
          </div>
          <div className="no-scrollbar flex w-full gap-[8px] overflow-x-auto" style={{ justifyContent: shots.length >= 6 ? "space-between" : "flex-start" }}>
            {shots.map((x, i) => (
              <Chip key={i} label={String(i + 1).padStart(2, "0")} active={i === sel} onClick={() => seekShot(i)} />
            ))}
          </div>
        </div>
        <InfoCard title="다음 슛에서 확인할 점">
          {corr.length ? (
            <ol className="flex flex-col gap-[8px]">
              {corr.map((c) => (
                <li key={c.rank}>
                  <span className="font-medium text-[#191816]">
                    {c.rank}. {c.area}
                  </span>
                  <br />
                  {c.message}
                </li>
              ))}
            </ol>
          ) : coach ? (
            "코치 기준으로 우선 교정할 점이 없어요."
          ) : (
            "이 기록은 코치 기준 분석 전에 만들어져서 교정 포인트가 없어요. 기본 수치만 볼 수 있어요."
          )}
        </InfoCard>

        <div className="flex flex-col gap-[12px]">
          <SectionTitle
            right={
              <Link href={`/result/${encodeURIComponent(id)}/shot/${sel + 1}`} className="font-kr text-[13px] font-medium text-[#66635d]">
                단계별 보기 ›
              </Link>
            }
          >
            {sel + 1}번째 슛 · {outcome}
          </SectionTitle>
          {coach ? (
            <ListCard>
              {coach.realtime.map((it, i) => (
                <CoachRow key={i} item={it} />
              ))}
            </ListCard>
          ) : null}
          <ListCard>
            {MAIN_METRICS.map((k) => shot?.metrics?.[k]).filter(Boolean).map((m, i) => (
              <MetricRow key={i} m={m!} />
            ))}
          </ListCard>
          <Link
            href={`/result/${encodeURIComponent(id)}/shot/${sel + 1}`}
            className="flex h-[54px] w-full items-center justify-center rounded-[999px] border border-[#dedbd4] bg-white font-kr text-[15px] font-bold text-[#191816]"
          >
            전체 항목 · 키프레임 보기
          </Link>
          <p className="font-kr text-[12px] leading-[18px] text-[#a3a3a3]">
            키 {s.result?.meta?.height_cm}cm{s.result?.meta?.height_assumed ? "(가정)" : ""} 기준 · 촬영 방향 {coach?.view ?? shot?.view ?? "-"} · 임계값은 코치 자문 기반 임시값이에요.
          </p>
        </div>
      </div>
    </Screen>
  );
}

/** 실시간 세션은 주석 영상을 요청할 때만 만든다 */
function RenderVideo({ id, initial }: { id: string; initial: boolean }) {
  const [busy, setBusy] = useState(initial);
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(async () => {
      const r = await fetch(`/api/sessions/${encodeURIComponent(id)}`, { cache: "no-store" }).then((x) => x.json()).catch(() => null);
      if (r?.hasVideo) window.location.reload();
      else if (r && !r.rendering) setBusy(false);
    }, 3000);
    return () => clearInterval(t);
  }, [busy, id]);
  return (
    <button
      onClick={async () => {
        setBusy(true);
        await fetch(`/api/sessions/${encodeURIComponent(id)}/render`, { method: "POST" }).catch(() => null);
      }}
      disabled={busy}
      className="absolute left-1/2 top-1/2 flex h-[44px] -translate-x-1/2 whitespace-nowrap -translate-y-1/2 cursor-pointer items-center gap-[8px] rounded-[999px] bg-[rgba(22,21,19,0.86)] px-[18px] font-kr text-[14px] font-bold text-[#fffaf2]"
    >
      {busy && <span className="inline-block size-[14px] animate-spin rounded-full border-2 border-[#ef6a38] border-t-transparent" />}
      {busy ? "분석 영상 만드는 중…" : "분석 영상 만들기"}
    </button>
  );
}
