"use client";
import { useEffect, useState } from "react";
import type { SessionSummary } from "@/lib/types";

const DAYS = ["월", "화", "수", "목", "금", "토", "일"];

export function sameDay(a: Date, b: Date) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** Figma 'ABC / Week strip' (34:1697) — 이번 주 월~일, 기록 있는 날 점 표시 */
export function WeekStrip({ sessions }: { sessions: SessionSummary[] }) {
  const [today, setToday] = useState<Date | null>(null);
  useEffect(() => setToday(new Date()), []);
  if (!today) return <div className="h-[67px]" />;
  const mon = new Date(today);
  mon.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  return (
    <div className="mx-auto flex h-[67px] w-[350px] max-w-full">
      {DAYS.map((label, i) => {
        const d = new Date(mon);
        d.setDate(mon.getDate() + i);
        const isToday = sameDay(d, today);
        const has = sessions.some((s) => sameDay(new Date(s.createdAt), d));
        const dot = isToday ? "bg-[#ef6a38]" : has ? "bg-[#111]" : "";
        return (
          <div key={label} className="relative flex h-[67px] flex-1 flex-col items-center">
            <p className={`font-kr text-[12px] ${isToday ? "font-bold text-[#191816]" : "font-medium text-[#6b6b6b]"}`}>{label}</p>
            <div className={`mt-[4px] flex size-[36px] items-center justify-center rounded-[99px] ${isToday ? "bg-[#191816]" : ""}`}>
              <p className={`font-geist text-[15px] font-medium ${isToday ? "text-[#fffaf2]" : "text-[#111]"}`}>{d.getDate()}</p>
            </div>
            <div className={`absolute top-[64px] size-[4px] rounded-[99px] ${dot}`} />
          </div>
        );
      })}
    </div>
  );
}

