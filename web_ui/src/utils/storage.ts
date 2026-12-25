import type { Course, Lesson, LessonReaderState, UserProfile } from '../types';

const KEYS = {
  profile: 'sd_user_profile_v3',
  courses: 'sd_courses_v3',
  lessons: 'sd_lessons_v3',
  glossary: 'sd_glossary_v3',
  readerPrefix: 'sd_reader_state_v3:',
};

export const DEFAULT_GLOSSARY = [
  'CPU',
  'RAM',
  'Algorithm',
  'Recursion',
  'DNA',
  'ATP',
  'HTTP',
  'API',
];

export const DEFAULT_COURSES: Course[] = [
  {
    id: 'course-cs-101',
    name: 'Computer Fundamentals',
    faculty: 'Dr. A. Rahman',
    code: 'CS 101',
    accentHex: '#15803d',
    createdAt: Date.now() - 86400000 * 6,
  },
  {
    id: 'course-bio-204',
    name: 'Cellular Biology',
    faculty: 'Prof. M. Nair',
    code: 'BIO 204',
    accentHex: '#0f766e',
    createdAt: Date.now() - 86400000 * 3,
  },
];

export function createStarterLessons(sourceLang: UserProfile['sourceLang'], targetLang: UserProfile['targetLang']): Lesson[] {
  const effectiveSource = sourceLang === 'auto' ? 'en' : sourceLang;
  return [
    {
      id: 'lesson-os-memory',
      courseId: 'course-cs-101',
      title: 'Lecture 04 — Memory Hierarchy & Caching',
      sourceFileName: 'Lecture_04_Memory_Hierarchy.pdf',
      translatedFileName: 'SLIDE DICTIONARY - Lecture_04_Memory_Hierarchy.pdf',
      sourceLang: effectiveSource,
      targetLang,
      pageCount: 6,
      translatedPages: 6,
      kind: 'sample',
      sampleDeckId: 'memory-hierarchy',
      addedAt: Date.now() - 86400000 * 4,
      lastReadPage: 0,
    },
    {
      id: 'lesson-algo-intro',
      courseId: 'course-cs-101',
      title: 'Lecture 05 — Searching & Time Complexity',
      sourceFileName: 'Lecture_05_Searching_Algorithms.pdf',
      translatedFileName: 'SLIDE DICTIONARY - Lecture_05_Searching_Algorithms.pdf',
      sourceLang: effectiveSource,
      targetLang,
      pageCount: 4,
      translatedPages: 4,
      kind: 'sample',
      sampleDeckId: 'searching-algorithms',
      addedAt: Date.now() - 86400000 * 2,
      lastReadPage: 0,
    },
    {
      id: 'lesson-cell-respiration',
      courseId: 'course-bio-204',
      title: 'Chapter 03 — Cellular Respiration Overview',
      sourceFileName: 'Chapter_03_Cellular_Respiration.pdf',
      translatedFileName: 'SLIDE DICTIONARY - Chapter_03_Cellular_Respiration.pdf',
      sourceLang: effectiveSource,
      targetLang,
      pageCount: 4,
      translatedPages: 4,
      kind: 'sample',
      sampleDeckId: 'cellular-respiration',
      addedAt: Date.now() - 86400000 * 1,
      lastReadPage: 0,
    },
  ];
}

export function loadProfile(): UserProfile | null {
  try {
    const raw = localStorage.getItem(KEYS.profile);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as UserProfile;
    if (!parsed || typeof parsed.name !== 'string') return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveProfile(profile: UserProfile): void {
  localStorage.setItem(KEYS.profile, JSON.stringify(profile));
}

export function loadCourses(): Course[] {
  try {
    const raw = localStorage.getItem(KEYS.courses);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveCourses(courses: Course[]): void {
  try {
    localStorage.setItem(KEYS.courses, JSON.stringify(courses));
  } catch (err) {
    console.warn('Could not save courses:', err);
  }
}

export function loadLessons(): Lesson[] {
  try {
    const raw = localStorage.getItem(KEYS.lessons);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveLessons(lessons: Lesson[]): void {
  try {
    localStorage.setItem(KEYS.lessons, JSON.stringify(lessons));
  } catch (err) {
    console.warn('Could not save lessons:', err);
  }
}

export function loadGlossary(): string[] {
  try {
    const raw = localStorage.getItem(KEYS.glossary);
    if (!raw) return DEFAULT_GLOSSARY;
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : DEFAULT_GLOSSARY;
  } catch {
    return DEFAULT_GLOSSARY;
  }
}

export function saveGlossary(terms: string[]): void {
  localStorage.setItem(KEYS.glossary, JSON.stringify(terms));
}

export function createDefaultReaderState(pageCount: number): LessonReaderState {
  const order = Array.from({ length: Math.max(1, pageCount) }, (_, i) => i);
  return {
    originalPage: 0,
    translatedPage: 0,
    bookmarks: [],
    notes: {},
    originalOrder: order,
    translatedOrder: [...order],
    viewMode: 'split',
    syncPages: true,
    syncScroll: true,
    swapped: false,
    splitRatio: 0.5,
    zoom: 1,
    zoomMode: 'fit-width',
    rotation: 0,
    readingTheme: 'paper',
    nightDimPages: true,
  };
}

export function loadReaderState(lessonId: string, pageCount: number): LessonReaderState {
  const fallback = createDefaultReaderState(pageCount);
  try {
    const raw = localStorage.getItem(`${KEYS.readerPrefix}${lessonId}`);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as Partial<LessonReaderState>;
    return {
      ...fallback,
      ...parsed,
      bookmarks: Array.isArray(parsed.bookmarks) ? parsed.bookmarks : [],
      notes: parsed.notes && typeof parsed.notes === 'object' ? parsed.notes : {},
      originalOrder:
        Array.isArray(parsed.originalOrder) && parsed.originalOrder.length > 0
          ? parsed.originalOrder
          : fallback.originalOrder,
      translatedOrder:
        Array.isArray(parsed.translatedOrder) && parsed.translatedOrder.length > 0
          ? parsed.translatedOrder
          : fallback.translatedOrder,
    };
  } catch {
    return fallback;
  }
}

export function saveReaderState(lessonId: string, state: LessonReaderState): void {
  try {
    localStorage.setItem(`${KEYS.readerPrefix}${lessonId}`, JSON.stringify(state));
  } catch {
    // ignore quota issues
  }
}

export function deleteReaderState(lessonId: string): void {
  try {
    localStorage.removeItem(`${KEYS.readerPrefix}${lessonId}`);
  } catch {
    // ignore
  }
}

export function clearAllData(): void {
  Object.keys(localStorage)
    .filter((k) => k.startsWith('sd_'))
    .forEach((k) => localStorage.removeItem(k));
}
