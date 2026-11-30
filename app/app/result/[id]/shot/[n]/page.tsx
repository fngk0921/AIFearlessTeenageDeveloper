"use client";
import { use, useMemo, useRef, useState } from "react";
import { Screen } from "@/components/Screen";
import { Badge, Chip, InfoCard, PageTitle, PlayButton, SectionTitle } from "@/components/ui";
import { CoachRow, GROUP_KO, ListCard, MetricRow } from "@/components/Metrics";
import { ShotChart } from "@/components/ShotChart";
import { fileUrl, useSession } from "@/lib/client";

type Phase = { key: string; label: string; match: RegExp; time: (ts: Record<string, number>) => number | undefined };
const PHASES: Phase[] = [
  { key: "dip_start", label: "준비", match: /딥시작/, time: (ts) => ts.dip_start },
  { key: "set", label: "상승", match: /셋포인트/, time: (ts) => ts.set },
  { key: "release", label: "릴리스", match: /릴리즈/, time: (ts) => ts.release },
  { key: "follow", label: "마무리", match: /팔로스루/, time: (ts) => (ts.release !== undefined ? ts.release + 0.4 : undefined) },
];

/** Figma 'Results / 개별 슛 상세' (22:1047) */
export default function ShotDetail({ params }: { params: Promise<{ id: string; n: string }> }) {
  const { id, n } = use(params);
  const idx = Math.max(0, parseInt(n, 10) - 1);
  const s = useSession(id);
  const [phase, setPhase] = useState("release");
  const [playing, setPlaying] = useState(false);
  const video = useRef<HTMLVideoElement>(null);

  const shot = useMemo(() => (s?.result?.shots ?? []).filter((x) => !x.error)[idx], [s, idx]);
  const series = s?.series?.shots?.[idx] ?? null;
  const kf = s?.keyframes.find((k) => k.shot === shot?.shot)?.files ?? [];
  const ts = shot?.times_s ?? {};
  const phases = PHASES.filter((p) => kf.some((f) => p.match.test(f)));
  const cur = phases.find((p) => p.key === phase) ?? phases[phases.length - 1];
  const img = cur ? kf.find((f) => cur.match.test(f)) : kf[0];
  const t0 = s?.result?.meta?.segments_s?.[0]?.[0] ?? 0;
  const estimated = shot?.release_status === "inferred" || (shot?.notes?.length ?? 0) > 0;
  const refMin = shot?.coach?.constants?.FOLLOW_ELBOW_MIN_DEG ?? 145;

  if (!s || !shot) return <Screen back>{s === null ? <p className="pt-[40px] font-kr text-[#66635d]">기록을 찾지 못했어요.</p> : null}</Screen>;

  return (
    <Screen back>
      <div className="flex flex-col gap-[24px]">
        <PageTitle eyebrow={`슛폼 분석 · ${idx + 1}번째 슛`} title={`${cur?.label ?? "릴리스"} 확인`} />
        <div className="relative h-[197px] w-full overflow-hidden rounded-[24px] bg-[#161513]">
          {playing && s.hasVideo ? (
            <video
              ref={video}
              src={fileUrl(id, "annotated.mp4")}
              autoPlay
              playsInline
              muted
              className="absolute inset-0 size-full object-contain"
              onLoadedMetadata={(e) => {
                const t = cur?.time(ts);
                if (t !== undefined) e.currentTarget.currentTime = Math.max(0, t - t0 - 0.6);
              }}
              onEnded={() => setPlaying(false)}
              onClick={() => setPlaying(false)}
            />
          ) : (
            img && <img alt={`${cur?.label} 키프레임`} src={fileUrl(id, `keyframes/${img}`)} className="absolute inset-0 size-full object-contain" />
          )}
          {!playing && s.hasVideo && <PlayButton onClick={() => setPlaying(true)} />}
          {estimated && <Badge className="left-[13px] top-[13px]">추정 주의</Badge>}
        </div>
        <div className="flex flex-col gap-[12px]">
          <div className="flex items-center gap-[8px]">
            {phases.map((p) => (
              <Chip
                key={p.key}
                label={p.label}
                active={p.key === cur?.key}
                onClick={() => {
                  setPhase(p.key);
                  setPlaying(false);
                }}
              />
            ))}
          </div>
          {series ? (
            <ShotChart
              t={series.t}
              v={series.elbow_deg}
              conf={series.elbow_conf}
              refMin={refMin}
              marks={phases.map((p) => ({ key: p.key, t: p.time(ts) ?? -1 }))}
              active={cur?.key}
            />
          ) : (
            <InfoCard title="팔꿈치 각도 그래프">이 기록에는 시계열 데이터가 없어 그래프를 그릴 수 없어요.</InfoCard>
          )}
          <InfoCard title={estimated ? "일부 관절 위치는 추정값이에요" : "관절 위치를 직접 측정했어요"}>
            {estimated ? (shot.notes?.[0] ?? "공에 가린 손목은 영상과 함께 확인해 주세요.") : "모든 단계에서 관절이 잘 보였어요."}
          </InfoCard>
        </div>

        {shot.coach &&
          Object.entries(shot.coach.groups).map(([g, items]) => (
            <div key={g} className="flex flex-col gap-[12px]">
              <SectionTitle>{GROUP_KO[g] ?? g}</SectionTitle>
              <ListCard>
                {items.map((it, i) => (
                  <CoachRow key={i} item={it} />
                ))}
              </ListCard>
            </div>
          ))}
        <div className="flex flex-col gap-[12px]">
          <SectionTitle>기본 수치 (전체)</SectionTitle>
          <ListCard>
            {Object.values(shot.metrics ?? {}).map((m, i) => (
              <MetricRow key={i} m={m} />
            ))}
          </ListCard>
        </div>
        {kf.length > 0 && (
          <div className="flex flex-col gap-[12px]">
            <SectionTitle>키프레임</SectionTitle>
            <div className="grid grid-cols-3 gap-[8px]">
              {kf.map((f) => (
                <a key={f} href={fileUrl(id, `keyframes/${f}`)} target="_blank" className="flex flex-col gap-[4px]">
                  <img alt={f} src={fileUrl(id, `keyframes/${f}`)} className="aspect-[9/16] w-full rounded-[14px] bg-[#161513] object-cover" />
                  <span className="truncate font-kr text-[11px] text-[#66635d]">{f.replace(/^shot\d+_\d_/, "").replace(".png", "")}</span>
                </a>
              ))}
            </div>
          </div>
        )}
      </div>
    </Screen>
  );
}
