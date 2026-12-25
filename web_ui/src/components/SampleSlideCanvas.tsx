import type { DemoSlideContent } from '../types';

interface SampleSlideCanvasProps {
  slide: DemoSlideContent;
  isRtl?: boolean;
  compact?: boolean;
}

export function SampleSlideCanvas({
  slide,
  isRtl = false,
  compact = false,
}: SampleSlideCanvasProps) {
  return (
    <div
      dir={isRtl ? 'rtl' : 'ltr'}
      className={`w-full aspect-[16/10] rounded-[10px] border border-[#d6dee2] bg-white text-[#131f24] shadow-[0_10px_30px_rgba(0,0,0,0.42)] overflow-hidden flex flex-col justify-between select-text ${
        compact ? 'p-2 text-[6px]' : 'p-6 md:p-9'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span
          className={`${compact ? 'text-[5.5px]' : 'text-[12px]'} font-extrabold text-[#4b606b] truncate`}
        >
          {slide.kicker}
        </span>
      </div>

      <div className={`flex-1 flex flex-col justify-center ${compact ? 'gap-1 my-1' : 'gap-4 my-4'}`}>
        <h3
          className={`font-black tracking-tight leading-tight text-[#131f24] ${
            compact ? 'text-[9px]' : 'text-2xl md:text-[28px]'
          }`}
        >
          {slide.title}
        </h3>

        {slide.subtitle && (
          <p
            className={`${
              compact ? 'text-[6px] leading-snug' : 'text-[14px] md:text-[15px] leading-relaxed'
            } font-semibold text-[#4b606b] max-w-[90%]`}
          >
            {slide.subtitle}
          </p>
        )}

        {slide.formula && (
          <div
            className={`font-mono font-bold ${
              compact ? 'text-[6px] px-1.5 py-0.5' : 'text-[14px] md:text-[16px] px-4 py-2.5'
            } rounded-[8px] border border-[#cbd5db] bg-[#f4f7f8] w-fit`}
          >
            {slide.formula}
          </div>
        )}

        {slide.diagramType && slide.diagramLabels && !compact && (
          <div className="my-1">
            {slide.diagramType === 'layers' && (
              <div className="flex flex-col items-center gap-1.5 max-w-md">
                {slide.diagramLabels.map((label, idx) => {
                  const widths = ['w-3/5', 'w-3/4', 'w-[88%]', 'w-full'];
                  return (
                    <div
                      key={label}
                      className={`${widths[idx] ?? 'w-full'} px-4 py-2 rounded-[8px] border text-center text-[12px] font-extrabold ${
                        idx === 0
                          ? 'bg-[#e8f8d8] border-[#58cc02] text-[#2e6b00]'
                          : 'bg-[#f4f7f8] border-[#cbd5db] text-[#1f2f38]'
                      }`}
                    >
                      {label}
                    </div>
                  );
                })}
              </div>
            )}

            {slide.diagramType === 'flow' && (
              <div className="flex items-center gap-2 flex-wrap">
                {slide.diagramLabels.map((label, idx) => (
                  <div key={label} className="flex items-center gap-2">
                    <div className="px-3.5 py-2 rounded-[8px] border border-[#cbd5db] bg-[#f4f7f8] text-[12px] font-extrabold">
                      {label}
                    </div>
                    {idx < slide.diagramLabels!.length - 1 && (
                      <span className="text-[14px] font-black text-[#46a302]" aria-hidden="true">
                        →
                      </span>
                    )}
                  </div>
                ))}
              </div>
            )}

            {slide.diagramType === 'comparison' && (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {slide.diagramLabels.map((label) => (
                  <div
                    key={label}
                    className="px-3 py-3 rounded-[8px] border border-[#cbd5db] bg-[#f4f7f8] text-center text-[12px] font-extrabold"
                  >
                    {label}
                  </div>
                ))}
              </div>
            )}

            {slide.diagramType === 'metrics' && (
              <div className="grid grid-cols-3 gap-2.5">
                {slide.diagramLabels.map((label) => (
                  <div
                    key={label}
                    className="px-3 py-3 rounded-[8px] border border-[#58cc02] bg-[#e8f8d8] text-[12px] font-extrabold text-center text-[#2e6b00]"
                  >
                    {label}
                  </div>
                ))}
              </div>
            )}

            {slide.diagramType === 'cycle' && (
              <div className="flex items-center gap-2 flex-wrap">
                {slide.diagramLabels.map((label, idx) => (
                  <div key={label} className="flex items-center gap-2">
                    <div
                      className={`px-3 py-2 rounded-full border text-[12px] font-extrabold ${
                        idx === 3
                          ? 'bg-[#e8f8d8] border-[#58cc02] text-[#2e6b00]'
                          : 'bg-[#f4f7f8] border-[#cbd5db]'
                      }`}
                    >
                      {label}
                    </div>
                    {idx < slide.diagramLabels!.length - 1 && (
                      <span className="text-[12px] font-bold text-[#4b606b]" aria-hidden="true">
                        ↻
                      </span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {slide.bullets && slide.bullets.length > 0 && (
          <ul
            className={`space-y-1.5 font-semibold text-[#23343d] ${
              compact ? 'text-[5.5px] leading-tight' : 'text-[14px] leading-relaxed'
            }`}
          >
            {slide.bullets.slice(0, compact ? 2 : slide.bullets.length).map((bullet, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span
                  className={`mt-1.5 rounded-full shrink-0 bg-[#58cc02] ${
                    compact ? 'w-1 h-1' : 'w-2 h-2'
                  }`}
                  aria-hidden="true"
                />
                <span>{bullet}</span>
              </li>
            ))}
          </ul>
        )}

        {slide.callout && !compact && (
          <div className="mt-1 px-4 py-2.5 rounded-[8px] border border-[#58cc02] bg-[#e8f8d8] text-[12px] font-extrabold text-[#2e6b00]">
            {slide.callout}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-[#e2e8ec]">
        <span className={`${compact ? 'text-[5px]' : 'text-[11px]'} font-bold text-[#617682]`}>
          {slide.footerNote ?? 'Slide Dictionary'}
        </span>
      </div>
    </div>
  );
}
