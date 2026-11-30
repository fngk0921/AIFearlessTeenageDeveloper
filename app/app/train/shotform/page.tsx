"use client";
import { Screen } from "@/components/Screen";
import { ActionButton, Badge, MediaCard, PageTitle, SectionTitle } from "@/components/ui";
import { RowDivider, StepperRow, ToggleRow } from "@/components/Stepper";
import { useProfile } from "@/lib/client";

const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));

/** Figma 'Train / 슛폼 교정 설정' (20:565) */
export default function ShotformSetup() {
  const [p, update] = useProfile();
  return (
    <Screen back bottom={<ActionButton label="카메라 열기" href="/train/camera" />} bottomHeight={54}>
      <div className="flex flex-col gap-[24px]">
        <PageTitle title="슛폼 교정" sub="측면·앞쪽 대각선 영상에서 슛 동작을 살펴봐요." />
        <MediaCard height={177}>
          <Badge className="left-[12px] top-[12px]">측면 촬영</Badge>
        </MediaCard>
        <div className="flex flex-col gap-[12px]">
          <SectionTitle>세션 설정</SectionTitle>
          <div className="flex w-full flex-col rounded-[24px] bg-white px-[16px]">
            <StepperRow label="목표 슛 횟수" value={`${p.targetShots}회`} onMinus={() => update({ targetShots: clamp(p.targetShots - 1, 1, 50) })} onPlus={() => update({ targetShots: clamp(p.targetShots + 1, 1, 50) })} />
            <RowDivider />
            <StepperRow label="훈련 시간" value={`${p.minutes}분`} onMinus={() => update({ minutes: clamp(p.minutes - 1, 1, 30) })} onPlus={() => update({ minutes: clamp(p.minutes + 1, 1, 30) })} />
            <RowDivider />
            <StepperRow label="내 키" value={`${p.heightCm}cm`} onMinus={() => update({ heightCm: clamp(p.heightCm - 1, 120, 230) })} onPlus={() => update({ heightCm: clamp(p.heightCm + 1, 120, 230) })} />
            <RowDivider />
            <StepperRow
              label="슛 거리"
              value={`${p.distanceM.toFixed(1)}m`}
              onMinus={() => update({ distanceM: clamp(Math.round((p.distanceM - 0.1) * 10) / 10, 1, 10) })}
              onPlus={() => update({ distanceM: clamp(Math.round((p.distanceM + 0.1) * 10) / 10, 1, 10) })}
            />
            <RowDivider />
            <ToggleRow label="음성 안내" on={p.voice} onChange={(v) => update({ voice: v })} />
          </div>
        </div>
      </div>
    </Screen>
  );
}
