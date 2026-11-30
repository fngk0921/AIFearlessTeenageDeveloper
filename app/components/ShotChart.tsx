"use client";

/**
 * Figma 'ABC / Results / Release chart' (팔꿈치 각도 · 시간(초)) 를 실제 시계열로 그린 버전.
 * 참고 범위 = 코치 기준 팔로스루 팔꿈치 각도(FOLLOW_ELBOW_MIN_DEG, 기본 145°) ~ 180°.
 */
export function ShotChart({
  t,
  v,
  conf,
  marks,
  active,
  refMin = 145,
  title = "팔꿈치 각도 · 시간(초)",
}: {
  t: number[];
  v: (number | null)[];
  conf: (number | null)[];
  marks: { key: string; t: number }[];
  active?: string;
  refMin?: number;
  title?: string;
}) {
  const W = 312;
  const H = 84;
  const t0 = t[0] ?? 0;
  const t1 = t[t.length - 1] ?? 1;
  const yMin = 40;
  const yMax = 185;
  const X = (x: number) => 6 + ((x - t0) / Math.max(1e-6, t1 - t0)) * (W - 12);
  const Y = (y: number) => 6 + (1 - (Math.min(yMax, Math.max(yMin, y)) - yMin) / (yMax - yMin)) * (H - 12);
  // 신뢰도 낮은 점은 빼고, 3점 중앙값으로 튐 제거
  const clean: (number | null)[] = v.map((y, i) => (y !== null && (conf[i] ?? 0) >= 30 ? y : null));
  const med = clean.map((y, i) => {
    const w = [clean[i - 1], y, clean[i + 1]].filter((z): z is number => z !== null && z !== undefined);
    if (y === null || w.length === 0) return null;
    return w.sort((a, b) => a - b)[Math.floor(w.length / 2)];
  });
  const segs: string[] = [];
  let cur = "";
  med.forEach((y, i) => {
    if (y === null) {
      if (cur) segs.push(cur);
      cur = "";
      return;
    }
    cur += `${cur ? "L" : "M"}${X(t[i]).toFixed(1)},${Y(y).toFixed(1)}`;
  });
  if (cur) segs.push(cur);
  const at = (tt: number) => {
    let bi = -1;
    let bd = 1e9;
    med.forEach((y, i) => {
      if (y === null) return;
      const d = Math.abs(t[i] - tt);
      if (d < bd) {
        bd = d;
        bi = i;
      }
    });
    return bi >= 0 && bd < 0.2 ? (med[bi] as number) : null;
  };
  const ticks: number[] = [];
  for (let s = 0; s <= t1 - t0 + 1e-6; s += 0.5) ticks.push(s);
  return (
    <div className="relative mx-auto h-[156px] w-[350px] max-w-full rounded-[28px] border border-solid border-[#ececea] bg-white">
      <div className="absolute left-[18px] right-[18px] top-[16px] flex h-[18px] items-center justify-between">
        <p className="font-kr text-[14px] font-medium text-[#111]">{title}</p>
        <div className="flex items-center gap-[6px]">
          <span className="hatch inline-block h-[10px] w-[14px] rounded-[2px] border border-[#ef6a38]/60" />
          <p className="font-kr text-[12px] font-normal text-[#6b6b6b]">참고 범위 ≥{refMin}°</p>
        </div>
      </div>
      <svg className="absolute left-[18px] top-[42px]" width={W} height={100} viewBox={`0 0 ${W} 100`}>
        <defs>
          <pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="4" height="4" fill="#f8e5db" />
            <line x1="0" y1="0" x2="0" y2="4" stroke="#ef6a38" strokeOpacity="0.45" strokeWidth="1" />
          </pattern>
          <linearGradient id="fade" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor="#191816" stopOpacity="0.08" />
            <stop offset="1" stopColor="#191816" stopOpacity="0" />
          </linearGradient>
        </defs>
        <rect x={0} y={Y(180)} width={W} height={Math.max(2, Y(refMin) - Y(180))} rx={3} fill="url(#hatch)" stroke="#191816" strokeOpacity="0.6" strokeWidth="0.8" />
        {segs.map((d, i) => (
          <path key={i} d={d} fill="none" stroke="#191816" strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {marks.map((m) => {
          const y = at(m.t);
          if (y === null || m.t < t0 || m.t > t1) return null;
          const inRef = y >= refMin;
          const isA = m.key === active;
          return (
            <g key={m.key}>
              <circle cx={X(m.t)} cy={Y(y)} r={isA ? 4.5 : 3.5} fill={inRef ? "#ef6a38" : "#191816"} stroke="#fff" strokeWidth={1.5} />
              {isA && (
                <g transform={`translate(${Math.min(W - 24, Math.max(24, X(m.t)))},${Math.max(10, Y(y) - 18)})`}>
                  <rect x={-22} y={-10} width={44} height={20} rx={10} fill="#191816" />
                  <text x={0} y={4} textAnchor="middle" fontSize="10.5" fill="#fff" fontFamily="var(--font-geist-sans)">
                    {Math.round(y)}°
                  </text>
                </g>
              )}
            </g>
          );
        })}
        {ticks.map((s) => (
          <text key={s} x={X(t0 + s)} y={97} textAnchor="middle" fontSize="10" fill="#737373" fontFamily="var(--font-geist-sans)">
            {Number.isInteger(s) ? s : s.toFixed(1)}
          </text>
        ))}
      </svg>
    </div>
  );
}
