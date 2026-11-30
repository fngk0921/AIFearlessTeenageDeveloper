"use client";
import { useMemo, useState } from "react";
import { Screen } from "@/components/Screen";
import { ActionButton, Chip, PageTitle, SessionRow, StateBlock } from "@/components/ui";
import { useSessions } from "@/lib/client";
import { sessionDetail, sessionValue } from "@/lib/format";

const FILTERS = ["전체", "슛폼", "자유투", "자유 슈팅"] as const;

/** Figma 'Home / 훈련 기록' (22:1121), '훈련 기록 · 슛폼' (22:1197), '훈련 기록 없음' (22:1259) */
export default function History() {
  const sessions = useSessions(4000);
  const [f, setF] = useState<(typeof FILTERS)[number]>("전체");
  const list = useMemo(() => (sessions ?? []).filter(() => f === "전체" || f === "슛폼"), [sessions, f]);
  const groups = useMemo(() => {
    const m = new Map<string, typeof list>();
    for (const s of list) {
      const d = new Date(s.createdAt);
      const k = `${d.getFullYear()}-${d.getMonth() + 1}`;
      m.set(k, [...(m.get(k) ?? []), s]);
    }
    return [...m.entries()];
  }, [list]);

  if (sessions && sessions.length === 0) {
    return (
      <Screen back bottom={<ActionButton label="훈련 고르기" href="/train" />} bottomHeight={54}>
        <StateBlock icon="/figma/imgIconBall-7adfedb6.svg" title="아직 훈련 기록이 없어요" detail={"첫 훈련을 마치면 영상과 분석 결과가\n여기에 표시돼요."} />
      </Screen>
    );
  }

  return (
    <Screen back>
      <div className="flex flex-col gap-[24px]">
        <PageTitle title="훈련 기록" sub="지난 훈련의 영상과 결과를 다시 볼 수 있어요." />
        <div className="flex items-center gap-[8px]">
          {FILTERS.map((x) => (
            <Chip key={x} label={x} active={x === f} onClick={() => setF(x)} />
          ))}
        </div>
        {sessions && list.length === 0 && (
          <p className="font-kr text-[15px] leading-[23px] text-[#66635d]">{f} 기록이 아직 없어요. 지금은 슛폼 교정만 분석할 수 있어요.</p>
        )}
        {groups.map(([k, items]) => (
          <div key={k} className="flex flex-col gap-[8px]">
            <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">{k.split("-")[1]}월</p>
            <div className="flex flex-col items-center rounded-[24px] bg-white px-[7px]">
              {items.map((s, i) => (
                <div key={s.id} className="w-full">
                  {i > 0 && <div className="mx-auto h-px w-[330px] max-w-full bg-[#dedbd4]" />}
                  <SessionRow
                    title={s.title}
                    detail={sessionDetail(s)}
                    value={s.status === "done" ? sessionValue(s) : "—"}
                    thumb={s.thumb}
                    href={s.status === "done" ? `/result/${encodeURIComponent(s.id)}` : `/analyzing/${encodeURIComponent(s.id)}`}
                  />
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Screen>
  );
}
