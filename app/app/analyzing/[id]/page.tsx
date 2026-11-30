"use client";
import { use, useState } from "react";
import { useRouter } from "next/navigation";
import { Screen } from "@/components/Screen";
import { ActionButton, BottomSheet, StateBlock } from "@/components/ui";
import { getPendingVideo, startJob, useJob, useProfile } from "@/lib/client";

/** Figma 'Train / 분석 중' (20:946), '분석 취소 확인' (20:1049), '분석 실패' (20:995), 'Results / 감지된 슛 없음' (22:1310) */
export default function Analyzing({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [p] = useProfile();
  const [sheet, setSheet] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const st = useJob(id, (s) => {
    if (s.status === "done" && (s.shots ?? 0) > 0) router.replace(`/result/${encodeURIComponent(id)}`);
  });

  const cancel = async () => {
    await fetch(`/api/jobs/${encodeURIComponent(id)}`, { method: "DELETE" });
    router.replace("/train");
  };

  const retry = async () => {
    const pv = getPendingVideo();
    if (!pv) return router.replace("/train/import");
    setRetrying(true);
    try {
      const nid = await startJob(pv.file, { heightCm: p.heightCm, distanceM: p.distanceM, source: pv.source });
      router.replace(`/analyzing/${encodeURIComponent(nid)}`);
    } catch {
      setRetrying(false);
    }
  };

  if (st?.status === "failed") {
    return (
      <Screen
        back
        onBack={() => router.replace("/train")}
        bottomHeight={116}
        bottom={
          <>
            <ActionButton label={retrying ? "다시 올리는 중…" : "다시 분석"} onClick={retry} disabled={retrying} />
            <ActionButton label="다른 영상 선택" tone="outline" href="/train/import" />
          </>
        }
      >
        <StateBlock icon="/figma/imgIconScan-15ff4a93.svg" title="영상을 분석하지 못했어요" detail={"영상 형식이나 길이를 확인하고\n같은 영상으로 다시 시도해 보세요."} />
        {st.error && <p className="mt-[24px] break-all text-center font-kr text-[12px] text-[#66635d]">{st.error}</p>}
      </Screen>
    );
  }

  if (st?.status === "done" && (st.shots ?? 0) === 0) {
    return (
      <Screen
        back
        onBack={() => router.replace("/train")}
        bottomHeight={116}
        bottom={
          <>
            <ActionButton label="다른 영상 선택" href="/train/import" />
            <ActionButton label="촬영 구도 확인" tone="outline" href="/train/import" />
          </>
        }
      >
        <StateBlock icon="/figma/imgIconScan-15ff4a93.svg" title="슛 장면을 찾지 못했어요" detail={"전신과 공이 함께 보이는 측면 영상으로\n다시 시도해 보세요."} />
      </Screen>
    );
  }

  const pct = Math.round((st?.progress ?? 0.02) * 100);
  return (
    <Screen back onBack={() => setSheet(true)} bottom={<ActionButton label="분석 취소" onClick={() => setSheet(true)} />} bottomHeight={54}>
      <div className="flex w-full flex-col items-center gap-[12px] pt-[175px]">
        <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#66635d]" data-testid="stage">
          {st?.stage ?? "영상 준비 중"}
        </p>
        <p className="font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#191816]">
          {st?.status === "done" ? "분석이 끝났어요" : "슛폼을 분석하고 있어요"}
        </p>
        <div className="relative h-[6px] w-[270px] overflow-hidden rounded-[999px] bg-[#dedbd4]">
          <div className="absolute left-0 top-0 h-[6px] rounded-[999px] bg-[#ef6a38] transition-[width] duration-700" style={{ width: `${pct}%` }} />
        </div>
        <p className="text-center font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#66635d]">장면을 나눈 뒤 관절 움직임과 슛 타이밍을 확인해요.</p>
        <p className="font-geist text-[13px] text-[#a3a3a3]">
          {pct}% · {Math.round(st?.elapsedS ?? 0)}초 경과
        </p>
      </div>
      <BottomSheet open={sheet} title="분석을 취소할까요?" detail="선택한 영상은 나중에 다시 분석할 수 있어요." onClose={() => setSheet(false)}>
        <ActionButton label="계속 분석" onClick={() => setSheet(false)} />
        <ActionButton label="분석 취소" tone="outline" onClick={cancel} />
      </BottomSheet>
    </Screen>
  );
}
