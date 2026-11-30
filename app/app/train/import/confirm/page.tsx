"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { ActionButton, InfoCard, PageTitle, PlayButton, Badge } from "@/components/ui";
import { RowDivider, StepperRow } from "@/components/Stepper";
import { getPendingVideo, startJob, useProfile } from "@/lib/client";
import { mmss } from "@/lib/format";

const r1 = (v: number) => Math.round(v * 10) / 10;

/** Figma 'Train / 가져온 영상 확인' (20:782) + 분석 구간/키 설정 */
export default function ConfirmVideo() {
  const router = useRouter();
  const [p, update] = useProfile();
  const [pending, setPending] = useState<ReturnType<typeof getPendingVideo>>(null);
  const [dur, setDur] = useState(0);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const video = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    const pv = getPendingVideo();
    if (!pv) router.replace("/train/import");
    setPending(pv);
  }, [router]);

  const submit = async () => {
    if (!pending) return;
    setBusy(true);
    setErr(null);
    try {
      const trimmed = end > 0 && end < dur - 0.05;
      const id = await startJob(pending.file, {
        heightCm: p.heightCm,
        distanceM: p.distanceM,
        start: start > 0 ? start : undefined,
        end: trimmed ? end : undefined,
        source: pending.source,
      });
      router.replace(`/analyzing/${encodeURIComponent(id)}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "업로드 실패");
      setBusy(false);
    }
  };

  return (
    <Screen
      back
      bottomHeight={116}
      bottom={
        <>
          <ActionButton label={busy ? "영상 올리는 중…" : "분석 시작"} onClick={submit} disabled={busy || !pending} />
          <ActionButton label="다른 영상 선택" tone="outline" href="/train/import" />
        </>
      }
    >
      <div className="flex flex-col gap-[24px]">
        <PageTitle eyebrow={`선택한 영상 · ${mmss(dur)}`} title="분석할 영상 확인" />
        <div className="relative h-[218px] w-full overflow-hidden rounded-[24px] bg-[#161513]">
          {pending && (
            <video
              ref={video}
              src={pending.url}
              className="absolute inset-0 size-full object-cover"
              playsInline
              muted
              onLoadedMetadata={(e) => {
                const d = e.currentTarget.duration || 0;
                setDur(d);
                setEnd(r1(d));
              }}
              onPause={() => setPlaying(false)}
              onPlay={() => setPlaying(true)}
              onClick={() => video.current?.pause()}
            />
          )}
          {!playing && <PlayButton size={52} onClick={() => video.current?.play()} />}
          <Badge className="right-[16px] top-[166px]">{mmss(dur)}</Badge>
        </div>
        <InfoCard title="슈팅이 잘 보이는지 확인">공을 들기 전부터 공을 놓은 뒤까지 담겼는지 확인해요.</InfoCard>
        <div className="flex w-full flex-col rounded-[24px] bg-white px-[16px]">
          <StepperRow label="분석 시작" value={`${start.toFixed(1)}초`} onMinus={() => setStart(Math.max(0, r1(start - 0.1)))} onPlus={() => setStart(Math.min(r1(end - 0.5), r1(start + 0.1)))} />
          <RowDivider />
          <StepperRow label="분석 끝" value={`${end.toFixed(1)}초`} onMinus={() => setEnd(Math.max(r1(start + 0.5), r1(end - 0.1)))} onPlus={() => setEnd(Math.min(r1(dur), r1(end + 0.1)))} />
          <RowDivider />
          <StepperRow label="내 키" value={`${p.heightCm}cm`} onMinus={() => update({ heightCm: p.heightCm - 1 })} onPlus={() => update({ heightCm: p.heightCm + 1 })} />
          <RowDivider />
          <StepperRow label="슛 거리" value={`${p.distanceM.toFixed(1)}m`} onMinus={() => update({ distanceM: r1(p.distanceM - 0.1) })} onPlus={() => update({ distanceM: r1(p.distanceM + 0.1) })} />
        </div>
        <p className="font-kr text-[12px] leading-[18px] text-[#66635d]">
          PC(CPU)에서 영상 1초당 약 7초 걸려요. 구간을 짧게 자르면 더 빨라요. {dur > 0 && `예상 약 ${Math.ceil(((end || dur) - start) * 6.7 + 20)}초`}
        </p>
        {err && <p className="font-kr text-[13px] text-[#c93218]">{err}</p>}
      </div>
    </Screen>
  );
}
