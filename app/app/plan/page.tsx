"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Screen } from "@/components/Screen";
import { Toast } from "@/components/ui";
import { WeekStrip, sameDay } from "@/components/WeekStrip";
import { G } from "@/lib/gradients";
import { useSessions } from "@/lib/client";

const WD = ["일", "월", "화", "수", "목", "금", "토"];

function DayLabel({ d, today }: { d: Date; today?: boolean }) {
  return (
    <div className="w-[40px] shrink-0">
      <p className={`font-kr text-[11px] ${today ? "font-bold text-[#c2421a]" : "font-medium text-[#6b6b6b]"}`}>{WD[d.getDay()]}</p>
      <p className="font-geist text-[16px] font-semibold text-[#111]">{String(d.getDate()).padStart(2, "0")}</p>
    </div>
  );
}

function Row({ d, title, detail, value, done, href }: { d: Date; title: string; detail: string; value: string; done?: boolean; href?: string }) {
  const body = (
    <div className="relative flex h-[48px] items-center">
      <DayLabel d={d} />
      <div className="flex w-[24px] justify-center">
        {done ? (
          <div className="relative z-10 flex size-[16px] items-center justify-center rounded-[99px] bg-[#111]">
            <img alt="" src="/figma/imgIconLucideCheck-fee50e69.svg" className="size-[9px]" />
          </div>
        ) : (
          <div className="relative z-10 size-[10px] rounded-[99px] bg-[#c9c9c6]" />
        )}
      </div>
      <div className="ml-[12px] flex min-w-0 flex-1 flex-col">
        <p className="truncate font-kr text-[15px] font-medium text-[#111]">{title}</p>
        <p className="truncate font-kr text-[13px] font-normal text-[#6b6b6b]">{detail}</p>
      </div>
      <p className="w-[55px] shrink-0 font-kr text-[15px] font-medium text-[#111]">{value}</p>
    </div>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

/** Figma 'Plan / 이번 주' (19:206) — 완료 항목은 실제 분석 기록, 나머지는 기본 루틴 */
export default function Plan() {
  const sessions = useSessions();
  const [today, setToday] = useState<Date | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  useEffect(() => setToday(new Date()), []);
  const soon = (m: string) => {
    setToast(m);
    setTimeout(() => setToast(null), 1800);
  };
  const mon = today ? new Date(today.getFullYear(), today.getMonth(), today.getDate() - ((today.getDay() + 6) % 7)) : null;
  const sun = mon ? new Date(mon.getFullYear(), mon.getMonth(), mon.getDate() + 6) : null;
  const doneThisWeek = (sessions ?? []).filter((s) => s.status === "done" && mon && new Date(s.createdAt) >= mon && today && !sameDay(new Date(s.createdAt), today)).slice(0, 2);
  const plus = (n: number) => (today ? new Date(today.getFullYear(), today.getMonth(), today.getDate() + n) : new Date());
  return (
    <Screen tab="plan" top={75}>
      <Toast msg={toast} />
      <div className="flex flex-col gap-[12px]">
        <div className="flex flex-col gap-[4px]">
          <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#66635d]">
            {mon && sun ? `${mon.getMonth() + 1}월 ${mon.getDate()}일–${sun.getDate()}일` : "\u00a0"}
          </p>
          <h1 className="font-kr text-[34px] font-medium leading-[43px] tracking-[-1.088px] text-[#191816]">Plan</h1>
          <p className="font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#66635d]">습관을 만드는 이번 주 훈련</p>
        </div>
        <div className="flex h-[40px] w-[174px] items-center gap-[8px] rounded-[999px] bg-[#ebe9e4] px-[4px]">
          <div className="flex h-[34px] w-[70px] items-center justify-center rounded-[999px] bg-white drop-shadow-[0px_1px_1px_rgba(17,17,17,0.08)]">
            <p className="font-kr text-[14px] font-medium text-[#191816]">이번 주</p>
          </div>
          <button onClick={() => soon("드릴 라이브러리는 준비 중이에요")} className="flex h-[34px] w-[88px] cursor-pointer items-center justify-center rounded-[999px]">
            <p className="font-kr text-[14px] font-medium text-[#66635d]">드릴</p>
          </button>
        </div>
        <WeekStrip sessions={sessions ?? []} />
        <div className="flex items-center justify-between">
          <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">주간 훈련</p>
          <button onClick={() => soon("일정 추가는 준비 중이에요")} className="flex h-[36px] cursor-pointer items-center font-kr text-[13px] font-medium text-[#ae3f1b]">
            일정 추가
          </button>
        </div>
        {today && (
          <div className="relative flex flex-col gap-[6px]">
            <div className="absolute left-[51px] top-[24px] h-[calc(100%-48px)] w-[2px] rounded-[1px] bg-[#dedbd4]" />
            {doneThisWeek.map((s) => (
              <Row key={s.id} d={new Date(s.createdAt)} title="슛폼 교정" detail="영상 분석 · 완료" value={`${s.shots}회`} done href={`/result/${encodeURIComponent(s.id)}`} />
            ))}
            {/* 오늘 카드 (AbcPlanTimelineToday) */}
            <div className="relative flex h-[165px]">
              <div className="pt-[16px]">
                <DayLabel d={today} today />
              </div>
              <div className="flex w-[24px] justify-center pt-[22px]">
                <div className="relative z-10 size-[12px] rounded-[99px] shadow-[0px_0px_0px_4px_#f5f5f4,0px_0px_0px_5px_#f3c7b6]" style={{ backgroundImage: G.dot }} />
              </div>
              <div className="relative ml-[12px] h-[165px] flex-1 overflow-hidden rounded-[22px] drop-shadow-[0px_12px_14px_rgba(17,17,17,0.14)]">
                <div className="absolute inset-0 rounded-[22px]" style={{ backgroundImage: G.planCard }} />
                <div className="absolute inset-0 rounded-[22px] bg-size-[100px_100px] bg-top-left opacity-40" style={{ backgroundImage: `url("/figma/imgAbcHomeHeroTodayWorkout-f76ac139.png")` }} />
                <div className="absolute left-[16px] right-[16px] top-[16px] flex justify-between">
                  <div>
                    <p className="font-kr text-[17px] font-bold tracking-[-0.34px] text-white">슛폼 교정</p>
                    <p className="font-kr text-[13px] font-normal text-[#a3a3a3]">오늘 · 영상 분석</p>
                  </div>
                  <p className="font-kr text-[17px] font-bold text-white">15회</p>
                </div>
                <div className="absolute left-[16px] right-[16px] top-[73px] flex items-center justify-between">
                  <p className="whitespace-pre font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#c7c0b6]">{`촬영  →  분석`}</p>
                  <div className="h-[2px] w-[132px] bg-[rgba(239,106,56,0.57)]" />
                </div>
                <div className="absolute left-[16px] right-[16px] top-[109px] flex gap-[8px]">
                  <Link href="/train/shotform" className="flex h-[40px] flex-1 items-center justify-center rounded-[99px] border border-[#333] font-kr text-[14px] font-medium text-white">
                    상세
                  </Link>
                  <Link href="/train/shotform" className="flex h-[38px] flex-1 items-center justify-center gap-[6px] rounded-[99px] bg-white font-kr text-[14px] font-medium text-[#111]">
                    <img alt="" src="/figma/imgIconLucidePlay-a8d163b5.svg" className="size-[12px]" />
                    시작
                  </Link>
                </div>
              </div>
            </div>
            <Row d={plus(2)} title="릴리스 유지" detail="측면 촬영 · 약 6분" value="15회" />
            <Row d={plus(4)} title="코트 자유 슈팅" detail="위치별 기록" value="12분" />
          </div>
        )}
      </div>
    </Screen>
  );
}
