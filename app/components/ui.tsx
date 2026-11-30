"use client";
import Link from "next/link";
import type { ReactNode, CSSProperties } from "react";
import { G } from "@/lib/gradients";

/** Figma 'Action / Button' (Primary · Outline) */
export function ActionButton({
  label,
  tone = "primary",
  href,
  onClick,
  disabled,
  type = "button",
}: {
  label: ReactNode;
  tone?: "primary" | "outline";
  href?: string;
  onClick?: () => void;
  disabled?: boolean;
  type?: "button" | "submit";
}) {
  const cls = `flex h-[54px] w-full items-center justify-center rounded-[999px] font-kr text-[15px] font-bold leading-[22px] tracking-[-0.12px] transition active:scale-[0.99] ${
    tone === "primary" ? "bg-[#191816] text-[#fffaf2]" : "border border-solid border-[#dedbd4] bg-white text-[#191816]"
  } ${disabled ? "opacity-40 pointer-events-none" : "cursor-pointer"}`;
  if (href) return <Link href={href} className={cls}>{label}</Link>;
  return (
    <button type={type} className={cls} onClick={onClick} disabled={disabled}>
      {label}
    </button>
  );
}

/** Figma 'ActionBrand' (주황 그라디언트 버튼, 가로 카메라 화면) */
export function ActionBrand({ label, onClick, className = "", style }: { label: string; onClick?: () => void; className?: string; style?: CSSProperties }) {
  return (
    <button
      onClick={onClick}
      className={`flex h-[54px] cursor-pointer items-center justify-center rounded-[999px] font-kr text-[15px] font-bold leading-[22px] tracking-[-0.12px] text-[#191816] ${className}`}
      style={{ backgroundImage: G.brandOrange, ...style }}
    >
      {label}
    </button>
  );
}

/** 화면 제목 (Figma '화면 제목': 캡션 13 + Display 34) */
export function PageTitle({ eyebrow, title, sub }: { eyebrow?: ReactNode; title: ReactNode; sub?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-[4px]">
      {eyebrow && <p className="font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#66635d]">{eyebrow}</p>}
      <h1 className="font-kr text-[34px] font-medium leading-[43px] tracking-[-1.088px] text-[#191816]">{title}</h1>
      {sub && <p className="font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#66635d]">{sub}</p>}
    </div>
  );
}

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="flex w-full items-center justify-between">
      <h2 className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">{children}</h2>
      {right}
    </div>
  );
}

/** 흰 카드 (radius/card 24) */
export function Card({ children, className = "", padded = true }: { children: ReactNode; className?: string; padded?: boolean }) {
  return <div className={`w-full rounded-[24px] bg-white ${padded ? "p-[16px]" : ""} ${className}`}>{children}</div>;
}

/** 제목 17 Bold + 본문 15 카드 (Figma '다음 슛에서 확인할 점', '촬영 구도' 등) */
export function InfoCard({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <Card className="flex flex-col items-start gap-[8px]">
      <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">{title}</p>
      <div className="font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#66635d]">{children}</div>
    </Card>
  );
}

export function Divider() {
  return <div className="mx-auto h-px w-[calc(100%-32px)] bg-[#dedbd4]" />;
}

/** Figma 'ListMenuRow' (Navigate: chevron / Add: plus) */
export function ListMenuRow({
  title,
  detail,
  icon = "chevron",
  href,
  onClick,
}: {
  title: ReactNode;
  detail?: ReactNode;
  icon?: "chevron" | "plus" | "none";
  href?: string;
  onClick?: () => void;
}) {
  const inner = (
    <>
      <div className="flex min-w-px flex-1 flex-col items-start text-left">
        <p className="font-kr text-[17px] font-bold leading-[24px] tracking-[-0.289px] text-[#191816]">{title}</p>
        {detail && <p className="font-kr text-[12px] font-normal leading-[18px] tracking-[-0.06px] text-[#66635d]">{detail}</p>}
      </div>
      {icon === "chevron" && <img alt="" src="/figma/imgIconChevron-8ac695a8.svg" className="size-[18px]" />}
      {icon === "plus" && <img alt="" src="/figma/imgIconPlus-083393b4.svg" className="size-[18px]" />}
    </>
  );
  const cls = "flex h-[64px] w-full cursor-pointer items-center gap-[12px] px-[16px]";
  if (href) return <Link href={href} className={cls}>{inner}</Link>;
  return (
    <button className={cls} onClick={onClick}>
      {inner}
    </button>
  );
}

/** 칩 (Figma '슛 선택' / 필터) */
export function Chip({ label, active, onClick, href }: { label: ReactNode; active?: boolean; onClick?: () => void; href?: string }) {
  const cls = `flex h-[34px] shrink-0 cursor-pointer items-center justify-center rounded-[999px] px-[12px] font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] ${
    active ? "bg-[#191816] text-[#fffaf2]" : "bg-white text-[#191816]"
  }`;
  if (href) return <Link href={href} className={cls}>{label}</Link>;
  return (
    <button className={cls} onClick={onClick}>
      {label}
    </button>
  );
}

/** 어두운 반투명 배지 (Figma '측면 촬영', '추정 주의', '0:04 / 0:08') */
export function Badge({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`absolute flex h-[29px] items-center justify-center rounded-[999px] bg-[rgba(22,21,19,0.86)] px-[12px] ${className}`}>
      <p className="whitespace-nowrap font-kr text-[13px] font-medium leading-[19px] tracking-[-0.13px] text-[#fffaf2]">{children}</p>
    </div>
  );
}

/** Figma 'ABC / History / Session row' */
export function SessionRow({
  title,
  detail,
  value,
  thumb,
  href,
}: {
  title: string;
  detail: string;
  value: string;
  thumb?: string;
  href?: string;
}) {
  const inner = (
    <>
      <div className="relative size-[44px] shrink-0 overflow-hidden rounded-[12px] bg-[#161513]">
        <img alt="" src={thumb || "/figma/imgAbc-7119b095.png"} className="absolute inset-0 size-full object-cover" />
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-[2px]">
        <p className="truncate font-kr text-[15px] font-medium text-[#111]">{title}</p>
        <p className="truncate font-kr text-[13px] font-normal text-[#6b6b6b]">{detail}</p>
      </div>
      <p className="w-[56px] shrink-0 font-geist text-[17px] font-normal text-[#111]">{value}</p>
    </>
  );
  const cls = "flex h-[64px] w-full items-center gap-[14px] px-[10px] text-left";
  return href ? (
    <Link href={href} className={cls}>
      {inner}
    </Link>
  ) : (
    <div className={cls}>{inner}</div>
  );
}

/** Figma 'StateMessage' + 아이콘 타일 (빈 상태 / 실패 / 권한) */
export function StateBlock({ icon, title, detail }: { icon: string; title: ReactNode; detail: ReactNode }) {
  return (
    <div className="flex w-full flex-col items-center gap-[16px] pt-[143px]">
      <div className="flex size-[66px] items-center justify-center rounded-[24px] bg-[#f8e5db]">
        <img alt="" src={icon} className="size-[29px]" />
      </div>
      <div className="flex w-[330px] max-w-full flex-col items-center gap-[8px]">
        <p className="text-center font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#191816]">{title}</p>
        <p className="whitespace-pre-line text-center font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#66635d]">{detail}</p>
      </div>
    </div>
  );
}

/** 하단 시트 (Figma '분석 취소 확인') */
export function BottomSheet({ open, title, detail, onClose, children }: { open: boolean; title: string; detail?: string; onClose: () => void; children: ReactNode }) {
  if (!open) return null;
  return (
    <div className="absolute inset-0 z-50">
      <div className="absolute inset-0 bg-[rgba(17,16,15,0.42)]" onClick={onClose} />
      <div className="absolute bottom-0 left-0 right-0 flex flex-col items-center gap-[16px] rounded-t-[28px] bg-white px-[20px] pb-[32px] pt-[12px]">
        <div className="h-[4px] w-[38px] rounded-[2px] bg-[#dedbd4]" />
        <div className="flex w-full items-center justify-between">
          <p className="font-kr text-[28px] font-medium leading-[36px] tracking-[-0.728px] text-[#191816]">{title}</p>
          <button aria-label="닫기" onClick={onClose} className="flex size-[36px] cursor-pointer items-center justify-center rounded-[999px] bg-[#ebe9e4]">
            <img alt="" src="/figma/imgIconClose-57a6f20a.svg" className="size-[17px]" />
          </button>
        </div>
        {detail && <p className="w-full font-kr text-[15px] font-normal leading-[23px] tracking-[-0.165px] text-[#66635d]">{detail}</p>}
        <div className="flex w-full flex-col gap-[16px] pb-[8px]">{children}</div>
      </div>
    </div>
  );
}

/** 사진/영상 카드 (Figma '분석 영상' 197px, '사진' 177px) */
export function MediaCard({ height = 197, children, src = "/figma/imgAbc-7119b095.png" }: { height?: number; children?: ReactNode; src?: string }) {
  return (
    <div className="relative w-full overflow-hidden rounded-[24px] bg-[#161513]" style={{ height }}>
      <img alt="" src={src} className="absolute inset-0 size-full object-cover" />
      {children}
    </div>
  );
}

export function PlayButton({ size = 45, onClick }: { size?: number; onClick?: () => void }) {
  return (
    <button
      aria-label="재생"
      onClick={onClick}
      className="absolute left-1/2 top-1/2 flex -translate-x-1/2 -translate-y-1/2 cursor-pointer items-center justify-center rounded-[999px] bg-[#252321]"
      style={{ width: size, height: size }}
    >
      <img alt="" src="/figma/imgIconPlay-6e11c24a.svg" className="size-[21px]" />
    </button>
  );
}

export function Toast({ msg }: { msg: string | null }) {
  if (!msg) return null;
  return (
    <div className="pointer-events-none absolute left-1/2 top-[120px] z-50 -translate-x-1/2 whitespace-nowrap rounded-[999px] bg-[rgba(22,21,19,0.9)] px-[16px] py-[8px] font-kr text-[13px] font-medium text-[#fffaf2]">
      {msg}
    </div>
  );
}
