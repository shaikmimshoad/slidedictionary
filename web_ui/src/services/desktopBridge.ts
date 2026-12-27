import type { LanguageCode } from '../types';

/**
 * Single integration adapter between Slide Dictionary (web UI)
 * and your offline desktop translation engine (PySide6 QWebChannel,
 * Electron IPC, Tauri invoke, or a local 127.0.0.1 HTTP service).
 *
 * All UI components call ONLY the functions exported here.
 * Connect your offline model by implementing `window.slideDictBridge`
 * (or editing the function bodies below).
 */

export interface ReaderPageQuality {
  page: number;
  flagged: boolean;
  ok: boolean;
  issues: string[];
  warnings: string[];
  overflowBlocks: string[];
  smallTextBlocks: string[];
  overlapPairs: Array<[string, string]>;
  stage2?: unknown;
}

export interface OfflineTranslatePageRequest {
  lessonId: string;
  originalFileName: string;
  originalBuffer: ArrayBuffer;
  /** 0-based page index inside the original PDF */
  pageIndex: number;
  /** 0-based display position inside the current reordered original view */
  displayPosition: number;
  sourceLang: LanguageCode;
  targetLang: LanguageCode;
  /** Terms to keep untouched in English */
  glossary: string[];
  /** PDF text layout engine: auto, qt-webengine, or pymupdf. */
  layoutEngine?: 'auto' | 'qt-webengine' | 'pymupdf';
  /** Minimum readable font size in CSS px before a block is flagged (default 9). */
  minFontPx?: number;
  /** Run Stage 2 thumbnail/ONNX QA on pages flagged by Stage 1. */
  runStage2?: boolean;
}

export interface OfflineTranslatePageResult {
  ok: boolean;
  /**
   * Optional single-page PDF bytes returned by the offline model.
   * When provided, SplitPdfReader automatically:
   *  - replaces the existing translated page in place, OR
   *  - restores a previously deleted page back to its original slot
   *    (pushing shifted-up lower pages back down).
   */
  translatedPageBuffer?: ArrayBuffer;
  /** Optional full updated translated PDF buffer (alternative to single page) */
  fullTranslatedPdfBuffer?: ArrayBuffer;
  message: string;
  /** Engine that produced the page (qt-webengine-harfbuzz / pymupdf). */
  layoutEngine?: string;
  /** Full QA report written next to the output PDF, when available. */
  qa?: unknown;
  /** Per-page QA entries for this page/lesson. */
  qaPages?: ReaderPageQuality[];
  /** True when the result came from the local translation cache. */
  cached?: boolean;
}

export interface OfflineTranslateLessonRequest {
  lessonId: string;
  originalFileName: string;
  originalBuffer: ArrayBuffer;
  sourceLang: LanguageCode;
  targetLang: LanguageCode;
  glossary: string[];
}

export interface OfflineTranslateLessonResult {
  ok: boolean;
  translatedBuffer?: ArrayBuffer;
  translatedPages?: number;
  message: string;
  layoutEngine?: string;
  qa?: unknown;
  qaPages?: ReaderPageQuality[];
  cached?: boolean;
}

export interface TranslationProgress {
  state?: string;
  text?: string;
  pct?: number;
  progress?: number;
  done?: number;
  total?: number;
}

export interface ConvertPresentationRequest {
  fileName: string;
  fileBuffer: ArrayBuffer;
}

export interface ConvertPresentationResult {
  ok: boolean;
  pdfBuffer?: ArrayBuffer;
  fileName?: string;
  pageCount?: number;
  message: string;
}

export interface SlideDictDesktopBridge {
  convertPresentation?: (
    req: ConvertPresentationRequest
  ) => Promise<ConvertPresentationResult> | ConvertPresentationResult;
  syncLanguages?: (sourceLang: string, targetLang: string) => void;
  prewarmTranslation?: () => boolean | void;
  translatePage?: (
    req: OfflineTranslatePageRequest
  ) => Promise<OfflineTranslatePageResult> | OfflineTranslatePageResult;
  translateLesson?: (
    req: OfflineTranslateLessonRequest
  ) => Promise<OfflineTranslateLessonResult> | OfflineTranslateLessonResult;
  onTranslationProgress?: (cb: (progress: TranslationProgress) => void) => () => void;
}

declare global {
  interface Window {
    slideDictBridge?: SlideDictDesktopBridge;
  }
}

export function isDesktopBridgeConnected(): boolean {
  return typeof window !== 'undefined' && Boolean(window.slideDictBridge);
}

/**
 * Starts loading the shared offline translation model in the background so the
 * first Translate click does not pay the model start-up cost.
 */
export function prewarmTranslationEngine(): void {
  try {
    window.slideDictBridge?.prewarmTranslation?.();
  } catch {
    // ignore bridge errors when running standalone in a browser
  }
}

/**
 * Notifies the offline desktop backend when the user chooses or changes
 * their From -> To translation language pair.
 */
export function syncLanguagePair(sourceLang: LanguageCode, targetLang: LanguageCode): void {
  try {
    window.slideDictBridge?.syncLanguages?.(sourceLang, targetLang);
  } catch {
    // Ignore bridge errors when running standalone in a browser
  }
}

/**
 * Hook point called by the "Translate this page again" button
 * at the top of the Original PDF pane.
 */
export async function translatePageOffline(
  req: OfflineTranslatePageRequest,
  onProgress?: (progress: TranslationProgress) => void
): Promise<OfflineTranslatePageResult> {
  const fn = window.slideDictBridge?.translatePage;
  if (typeof fn === 'function') {
    const unsubscribe = onProgress
      ? window.slideDictBridge?.onTranslationProgress?.(onProgress)
      : undefined;
    try {
      return await fn(req);
    } finally {
      try {
        unsubscribe?.();
      } catch {
        // ignore listener cleanup errors
      }
    }
  }

  return {
    ok: false,
    message: 'Offline translation engine is not connected yet.',
  };
}

/**
 * Optional hook point for translating an entire lesson PDF offline.
 */
export async function translateLessonOffline(
  req: OfflineTranslateLessonRequest,
  onProgress?: (progress: TranslationProgress) => void
): Promise<OfflineTranslateLessonResult> {
  const fn = window.slideDictBridge?.translateLesson;
  if (typeof fn === 'function') {
    const unsubscribe = onProgress
      ? window.slideDictBridge?.onTranslationProgress?.(onProgress)
      : undefined;
    try {
      return await fn(req);
    } finally {
      try {
        unsubscribe?.();
      } catch {
        // ignore listener cleanup errors
      }
    }
  }

  return {
    ok: false,
    message: 'Offline translation engine is not connected yet.',
  };
}


/**
 * Converts a .ppt or .pptx presentation file to PDF via the connected bridge
 * (LibreOffice on Windows desktop, or browser PPTX renderer in Preview Testing).
 */
export async function convertPresentationToPdf(
  req: ConvertPresentationRequest,
  onProgress?: (progress: TranslationProgress) => void
): Promise<ConvertPresentationResult> {
  const fn = window.slideDictBridge?.convertPresentation;
  if (typeof fn === 'function') {
    const unsubscribe = onProgress
      ? window.slideDictBridge?.onTranslationProgress?.(onProgress)
      : undefined;
    try {
      return await fn(req);
    } finally {
      try {
        unsubscribe?.();
      } catch {
        // ignore listener cleanup errors
      }
    }
  }
  return {
    ok: false,
    message:
      'PowerPoint (.ppt/.pptx) conversion requires the desktop app bridge (LibreOffice Portable).',
  };
}
