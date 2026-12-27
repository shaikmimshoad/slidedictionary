export interface CleanTranslationStatus {
  label: string;
  detail: string;
  pageInfo?: string;
}

/**
 * Turns raw backend progress text into calm, user-facing information
 * (never showing internal engine names, file paths, or OCR warnings).
 */
export function formatTranslationStatus(
  rawText?: string,
  pct?: number
): CleanTranslationStatus {
  const raw = (rawText || '').trim();
  const lower = raw.toLowerCase();

  let pageInfo: string | undefined;
  const pageMatch = raw.match(/(?:page|slide)\s*(\d+)\s*(?:\/|of)\s*(\d+)/i);
  if (pageMatch) {
    pageInfo = `Page ${pageMatch[1]} of ${pageMatch[2]}`;
  } else {
    const bracketMatch = raw.match(/\[\s*(\d+)\s*\/\s*(\d+)\s*\]/);
    if (bracketMatch) {
      pageInfo = `Page ${bracketMatch[1]} of ${bracketMatch[2]}`;
    }
  }

  let detail = 'Translating slides...';
  if (/cached|already translated|loaded instantly/i.test(lower)) {
    detail = 'Loading saved translation...';
  } else if (/convert|powerpoint|libreoffice|preparing/i.test(lower)) {
    detail = 'Preparing slides...';
  } else if (/load|init|model|starting|warm/i.test(lower)) {
    detail = 'Getting ready...';
  } else if (/ocr|detect|image|diagram|caption|scan|extract|read/i.test(lower)) {
    detail = 'Reading slide content...';
  } else if (/render|layout|build|write|sav|export|merg|assembl|pdf/i.test(lower)) {
    detail = 'Building translated PDF...';
  } else if (/complete|done|finish/i.test(lower) || (typeof pct === 'number' && pct >= 100)) {
    detail = 'Finishing up...';
  }

  return {
    label: 'Translating',
    detail,
    pageInfo,
  };
}
