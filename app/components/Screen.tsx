"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";

export type Tab = "home" | "plan" | "train" | "profile";

/** iOS 상태 표시줄 (Figma 인스턴스 10:442 를 3x PNG로 내보낸 것) */
export function StatusBar({ dark = false }: { dark?: boolean }) {
  if (dark) {
    return (
      <div className="absolute left-0 right-0 top-0 z-30 flex h-[62px] items-center justify-between px-[56px] pt-[8px] text-white pointer-events-none">
        <span className="font-geist text-[17px] font-semibold">9:41</span>
        <span className="flex items-center gap-[6px]">
          {/* 다크 화면에서는 같은 Figma 아이콘을 흰색으로 반전 */}
          <img alt="" src="/figma/chrome/sb-wifi.svg" width={19} height={14} className="invert" />
          <img alt="" src="/figma/chrome/sb-battery.svg" width={29} height={14} className="invert" />
        </span>
      </div>
    );
  }
  return (
    <img
      alt=""
      src="/figma/chrome/statusbar.png"
      className="pointer-events-none absolute left-0 top-0 z-30 h-[62px] w-full select-none object-cover object-top"
    />
  );
}

/** 상단 툴바 (Figma 'Toolbar / iOS 27 · back'). share=true 면 공유 버튼 포함 버전 */
export function Toolbar({ share = false, onBack, onShare }: { share?: boolean; onBack?: () => void; onShare?: () => void }) {
  const router = useRouter();
  return (
    <div className="absolute left-0 right-0 top-[55px] z-20 h-[74px]">
      <img
        alt=""
        src={share ? "/figma/chrome/toolbar-back-share.png" : "/figma/chrome/toolbar-back.png"}
        className="pointer-events-none h-[74px] w-full select-none object-cover object-top"
      />
      <button
        aria-label="뒤로"
        className="absolute left-[9px] top-[1px] h-[51px] w-[52px] cursor-pointer"
        onClick={() => (onBack ? onBack() : router.back())}
      />
      {share && <button aria-label="공유" className="absolute right-[9px] top-[1px] h-[51px] w-[52px] cursor-pointer" onClick={onShare} />}
    </div>
  );
}

/** 하단 탭 바 (Figma 'Tab Bar - iPhone', 탭별 선택 상태 PNG) + 프로토타입 핫스팟 */
export function TabBar({ active }: { active: Tab }) {
  const tabs: { key: Tab; href: string; label: string; left: number }[] = [
    { key: "home", href: "/", label: "Home", left: 18 },
    { key: "plan", href: "/plan", label: "Plan", left: 110 },
    { key: "train", href: "/train", label: "Train", left: 204 },
    { key: "profile", href: "/profile", label: "Profile", left: 295 },
  ];
  return (
    <nav className="absolute bottom-0 left-0 right-0 z-20 h-[95px]">
      <img alt="" src={`/figma/chrome/tabbar-${active}.png`} className="pointer-events-none h-[95px] w-full select-none object-cover object-top" />
      {tabs.map((t) => (
        <Link
          key={t.key}
          href={t.href}
          aria-label={t.label}
          aria-current={t.key === active ? "page" : undefined}
          className="absolute top-[5px] h-[56px] w-[22.9%]"
          style={{ left: `${(t.left / 402) * 100}%` }}
        />
      ))}
    </nav>
  );
}

export function HomeIndicator({ light = false }: { light?: boolean }) {
  return (
    <div
      className={`pointer-events-none absolute bottom-[11px] left-1/2 z-40 h-[4px] w-[130px] -translate-x-1/2 rounded-[2px] ${light ? "bg-[#fffaf2]" : "bg-[#191816]"}`}
    />
  );
}

/**
 * 세로 화면 골격. 상태 표시줄 + (툴바|탭바) + 스크롤 콘텐츠 + 하단 버튼 영역.
 * top: 콘텐츠 시작 y (탭 화면 74, 뒤로가기 화면 120 — Figma 값)
 */
export function Screen({
  children,
  tab,
  back,
  share,
  onBack,
  onShare,
  bottom,
  bottomHeight = 0,
  top,
  dark = false,
  className = "",
}: {
  children: ReactNode;
  tab?: Tab;
  back?: boolean;
  share?: boolean;
  onBack?: () => void;
  onShare?: () => void;
  bottom?: ReactNode;
  bottomHeight?: number;
  top?: number;
  dark?: boolean;
  className?: string;
}) {
  const padTop = top ?? (back ? 132 : 74);
  const padBottom = tab ? 120 : bottom ? bottomHeight + 84 : 60;
  return (
    <div className={`relative h-full w-full overflow-hidden ${dark ? "bg-[#161513]" : "bg-[#f4f3f0]"}`}>
      <StatusBar dark={dark} />
      {back && <Toolbar share={share} onBack={onBack} onShare={onShare} />}
      <main
        className={`no-scrollbar absolute inset-0 overflow-y-auto px-[20px] ${className}`}
        style={{ paddingTop: padTop, paddingBottom: padBottom }}
      >
        {children}
      </main>
      {back && <div className={`pointer-events-none absolute inset-x-0 top-0 z-20 h-[56px] ${dark ? "bg-[#161513]" : "bg-[#f4f3f0]"}`} />}
      {bottom && (
        <div
          className="pointer-events-none absolute inset-x-0 bottom-0 z-10"
          style={{ height: bottomHeight + 84, background: dark ? "linear-gradient(180deg, rgba(22,21,19,0) 0%, #161513 28%)" : "linear-gradient(180deg, rgba(244,243,240,0) 0%, #f4f3f0 28%)" }}
        />
      )}
      {bottom && (
        <div className="absolute bottom-[54px] left-[20px] right-[20px] z-20 flex flex-col gap-[8px]">{bottom}</div>
      )}
      {tab && <TabBar active={tab} />}
      <HomeIndicator light={dark} />
    </div>
  );
}
