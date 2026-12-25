export type LanguageCode =
  | 'auto'
  | 'as'
  | 'bn'
  | 'brx'
  | 'doi'
  | 'en'
  | 'gu'
  | 'hi'
  | 'kn'
  | 'ks'
  | 'kok'
  | 'mai'
  | 'ml'
  | 'mni'
  | 'mr'
  | 'ne'
  | 'or'
  | 'pa'
  | 'sat'
  | 'sd'
  | 'ta'
  | 'te'
  | 'ur';

export interface LanguageOption {
  code: LanguageCode;
  name: string;
  nativeName: string;
  script: string;
  rtl?: boolean;
  note?: string;
}

export interface UserProfile {
  name: string;
  sourceLang: LanguageCode;
  targetLang: LanguageCode;
  onboardingDone: boolean;
}

export interface DemoSlideContent {
  kicker: string;
  title: string;
  subtitle?: string;
  bullets?: string[];
  formula?: string;
  callout?: string;
  diagramType?: 'layers' | 'cycle' | 'comparison' | 'metrics' | 'flow';
  diagramLabels?: string[];
  footerNote?: string;
}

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

export interface Lesson {
  id: string;
  courseId: string;
  title: string;
  sourceFileName: string;
  translatedFileName?: string;
  sourceLang: LanguageCode;
  targetLang: LanguageCode;
  pageCount: number;
  translatedPages: number;
  kind: 'pdf' | 'sample';
  sampleDeckId?: string;
  hasOriginalBlob?: boolean;
  hasTranslatedBlob?: boolean;
  addedAt: number;
  lastReadPage?: number;
  lastReadAt?: number;
  /** Engine used for the current translated PDF (qt-webengine-harfbuzz / pymupdf). */
  layoutEngine?: string;
  /** Minimum readable font size (CSS px) used for the current translated PDF. */
  minFontPx?: number;
  /** Per-page Stage 1/2 QA results, keyed by translated page number. */
  qaPages?: ReaderPageQuality[];
  /** Translated page numbers flagged for review/re-translation. */
  qaFlaggedPages?: number[];
}

export interface Course {
  id: string;
  name: string;
  faculty: string;
  code?: string;
  accentHex: string;
  /** Optional course/subject cover photo stored as a compact data URL. */
  coverImage?: string;
  /** Optional faculty photo stored as a compact data URL. */
  facultyImage?: string;
  createdAt: number;
}

export type ReaderViewMode = 'split' | 'original' | 'translated' | 'stacked';
export type ReaderTheme = 'paper' | 'sepia' | 'night';
export type ZoomFitMode = 'fit-width' | 'fit-page' | 'custom';

export interface LessonReaderState {
  originalPage: number;
  translatedPage: number;
  bookmarks: number[];
  notes: Record<number, string>;
  originalOrder: number[];
  translatedOrder: number[];
  viewMode: ReaderViewMode;
  syncPages: boolean;
  syncScroll: boolean;
  swapped: boolean;
  splitRatio: number;
  zoom: number;
  zoomMode: ZoomFitMode;
  rotation: number;
  readingTheme: ReaderTheme;
  nightDimPages: boolean;
}

export interface SearchMatch {
  pane: 'original' | 'translated';
  pageIndex: number;
  snippet: string;
  matchIndex: number;
}
