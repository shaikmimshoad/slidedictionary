/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useRef, useState } from 'react';
import { Loader2, RotateCcw } from 'lucide-react';
import { CourseModal, ImportPdfModal, SettingsModal, type ImportMode } from './components/CourseModals';
import { OnboardingFlow } from './components/OnboardingFlow';
import { SplitPdfReader } from './components/SplitPdfReader';
import { WorkspaceView } from './components/WorkspaceView';
import { convertPresentationToPdf, prewarmTranslationEngine, syncLanguagePair, translateLessonOffline, type TranslationProgress } from './services/desktopBridge';
import type { Course, Lesson, UserProfile } from './types';
import { clearAllPdfBlobs, deletePdfBlob, loadPdfBlob, pdfStorageKey, savePdfBlob } from './utils/pdfDb';
import { detectPdfLanguage } from './utils/pdfTools';
import {
  clearAllData,
  createStarterLessons,
  DEFAULT_COURSES,
  deleteReaderState,
  loadCourses,
  loadGlossary,
  loadLessons,
  loadProfile,
  saveCourses,
  saveGlossary,
  saveLessons,
  saveProfile,
} from './utils/storage';

export default function App() {
  const [profile, setProfile] = useState<UserProfile | null>(() => loadProfile());
  const [courses, setCourses] = useState<Course[]>(() => loadCourses());
  const [lessons, setLessons] = useState<Lesson[]>(() => loadLessons());
  const [glossary, setGlossary] = useState<string[]>(() => loadGlossary());

  const [activeCourseId, setActiveCourseId] = useState<string | null>(null);
  const [activeLessonId, setActiveLessonId] = useState<string | null>(null);

  const [courseModalState, setCourseModalState] = useState<{
    open: boolean;
    editing: Course | null;
  }>({ open: false, editing: null });
  const [importModalState, setImportModalState] = useState<{
    courseId: string;
    mode: ImportMode;
  } | null>(null);
  const directImportInputRef = useRef<HTMLInputElement | null>(null);
  const pendingImportRef = useRef<{ courseId: string; multiple: boolean } | null>(null);
  const [importingFiles, setImportingFiles] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [resetConfirmOpen, setResetConfirmOpen] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [translatingLessons, setTranslatingLessons] = useState<
    Record<string, { text: string; pct: number }>
  >({});

  // Persist changes to localStorage and notify offline desktop bridge
  useEffect(() => {
    if (profile) {
      saveProfile(profile);
      syncLanguagePair(profile.sourceLang, profile.targetLang);
    }
  }, [profile]);

  useEffect(() => {
    if (profile?.onboardingDone) saveCourses(courses);
  }, [courses, profile?.onboardingDone]);

  useEffect(() => {
    if (profile?.onboardingDone) saveLessons(lessons);
  }, [lessons, profile?.onboardingDone]);

  useEffect(() => {
    if (profile?.onboardingDone) saveGlossary(glossary);
  }, [glossary, profile?.onboardingDone]);

  // Once the workspace is open, warm the shared translation model off the UI
  // thread. This removes the model-load delay from the first Translate click.
  useEffect(() => {
    if (!profile?.onboardingDone) return undefined;
    const timer = window.setTimeout(() => prewarmTranslationEngine(), 1200);
    return () => window.clearTimeout(timer);
  }, [profile?.onboardingDone]);

  const handleCompleteOnboarding = (nextProfile: UserProfile) => {
    setProfile(nextProfile);
    saveProfile(nextProfile);
    if (courses.length === 0) {
      const starterCourses = DEFAULT_COURSES;
      const starterLessons = createStarterLessons(nextProfile.sourceLang, nextProfile.targetLang);
      setCourses(starterCourses);
      setLessons(starterLessons);
      saveCourses(starterCourses);
      saveLessons(starterLessons);
    }
  };

  const handleSaveCourse = (data: {
    name: string;
    faculty: string;
    code: string;
    accentHex: string;
    coverImage: string;
    facultyImage: string;
  }) => {
    const images = {
      coverImage: data.coverImage || undefined,
      facultyImage: data.facultyImage || undefined,
    };
    if (courseModalState.editing) {
      setCourses((prev) =>
        prev.map((c) =>
          c.id === courseModalState.editing!.id ? { ...c, ...data, ...images } : c
        )
      );
    } else {
      const newCourse: Course = {
        id: `course-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        name: data.name,
        faculty: data.faculty,
        code: data.code || undefined,
        accentHex: data.accentHex,
        ...images,
        createdAt: Date.now(),
      };
      setCourses((prev) => [newCourse, ...prev]);
      setActiveCourseId(newCourse.id);
    }
    setCourseModalState({ open: false, editing: null });
  };

  const handleDeleteCourse = (courseId: string) => {
    const affected = lessons.filter((l) => l.courseId === courseId);
    affected.forEach((l) => {
      deletePdfBlob(pdfStorageKey(l.id, 'original'));
      deletePdfBlob(pdfStorageKey(l.id, 'translated'));
      deleteReaderState(l.id);
    });
    setLessons((prev) => prev.filter((l) => l.courseId !== courseId));
    setCourses((prev) => prev.filter((c) => c.id !== courseId));
    if (activeCourseId === courseId) setActiveCourseId(null);
  };

  const handleDeleteLesson = (lessonId: string) => {
    deletePdfBlob(pdfStorageKey(lessonId, 'original'));
    deletePdfBlob(pdfStorageKey(lessonId, 'translated'));
    deleteReaderState(lessonId);
    setLessons((prev) => prev.filter((l) => l.id !== lessonId));
    if (activeLessonId === lessonId) setActiveLessonId(null);
  };

  const handleImportedLessons = (imported: Lesson[]) => {
    if (!imported.length) return;
    setLessons((prev) => [...imported, ...prev]);
    const courseId = importModalState?.courseId ?? null;
    if (courseId) setActiveCourseId(courseId);
    setImportModalState(null);
    // Stay on the course page so the new lesson card(s), Translate button and
    // progress bar are visible exactly like the previous UI.
    setActiveLessonId(null);
  };

  const handleOpenDirectImport = (courseId: string, multiple: boolean) => {
    if (importingFiles) return;
    pendingImportRef.current = { courseId, multiple };
    const input = directImportInputRef.current;
    if (!input) return;
    input.multiple = multiple;
    input.value = '';
    input.click();
  };

  const handleDirectFilesSelected = async (fileList: FileList | null) => {
    const target = pendingImportRef.current;
    pendingImportRef.current = null;
    if (!target || !fileList || fileList.length === 0) return;
    const picked = Array.from(fileList).filter((f) =>
      f.type === 'application/pdf' ||
      f.type === 'application/vnd.ms-powerpoint' ||
      f.type === 'application/vnd.openxmlformats-officedocument.presentationml.presentation' ||
      /\.(pdf|pptx?)$/i.test(f.name)
    );
    const files = target.multiple ? picked : picked.slice(0, 1);
    if (!files.length) return;
    setImportingFiles(true);
    try {
      const created: Lesson[] = [];
      const srcDefault = profile?.sourceLang ?? 'en';
      const tgtDefault = profile?.targetLang ?? 'bn';
      for (const file of files) {
        const rawBuffer = await file.arrayBuffer();
        const isPresentation = /\.pptx?$/i.test(file.name);
        let buffer = rawBuffer;
        let storedFileName = file.name;
        if (isPresentation) {
          const conv = await convertPresentationToPdf({
            fileName: file.name,
            fileBuffer: rawBuffer,
          });
          if (!conv.ok || !conv.pdfBuffer) {
            throw new Error(conv.message || `Could not convert ${file.name} to PDF.`);
          }
          buffer = conv.pdfBuffer;
          storedFileName = conv.fileName || file.name.replace(/\.pptx?$/i, '.pdf');
        }
        const info = await detectPdfLanguage(buffer);
        const id = `lesson-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
        await savePdfBlob(pdfStorageKey(id, 'original'), buffer);
        created.push({
          id,
          courseId: target.courseId,
          title: file.name.replace(/\.(pdf|pptx?)$/i, ''),
          sourceFileName: storedFileName,
          sourceLang: srcDefault === 'auto' ? info.language : srcDefault,
          targetLang: tgtDefault,
          pageCount: Math.max(1, info.pageCount),
          translatedPages: 0,
          kind: 'pdf',
          hasOriginalBlob: true,
          hasTranslatedBlob: false,
          addedAt: Date.now(),
          lastReadPage: 0,
        });
      }
      if (created.length) {
        setLessons((prev) => [...created, ...prev]);
        setActiveCourseId(target.courseId);
        setActiveLessonId(null);
      }
    } catch (err) {
      window.alert(`Could not import file: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setImportingFiles(false);
    }
  };

  const handleTranslateLesson = async (lesson: Lesson) => {
    // The local model is CPU-heavy and uses one shared engine: never start two
    // whole-lesson translations at once. Reading other lessons stays available.
    if (Object.keys(translatingLessons).length > 0) return;
    setTranslatingLessons((prev) => ({
      ...prev,
      [lesson.id]: { text: 'Starting offline translation...', pct: 0 },
    }));
    try {
      const originalBuffer = await loadPdfBlob(pdfStorageKey(lesson.id, 'original'));
      if (!originalBuffer) throw new Error('Original PDF file not found.');
      const result = await translateLessonOffline(
        {
          lessonId: lesson.id,
          originalFileName: lesson.sourceFileName,
          originalBuffer,
          sourceLang: lesson.sourceLang === 'auto' ? 'en' : lesson.sourceLang,
          targetLang: lesson.targetLang,
          glossary,
        },
        (progress: TranslationProgress) => {
          const text = progress.text || 'Translating with offline model...';
          let pct = typeof progress.pct === 'number' ? progress.pct : 0;
          if ((!pct || pct <= 0) && progress.done && progress.total) {
            pct = Math.round((progress.done / progress.total) * 100);
          }
          setTranslatingLessons((prev) => ({
            ...prev,
            [lesson.id]: { text, pct: Math.max(0, Math.min(100, pct)) },
          }));
        }
      );
      if (!result.ok || !result.translatedBuffer) {
        throw new Error(result.message || 'Translation failed.');
      }
      const translatedBuffer = result.translatedBuffer;
      await savePdfBlob(pdfStorageKey(lesson.id, 'translated'), translatedBuffer);
      const translatedPages = Math.min(
        result.translatedPages && result.translatedPages > 0
          ? result.translatedPages
          : lesson.pageCount,
        lesson.pageCount
      );
      setLessons((prev) =>
        prev.map((item) =>
          item.id === lesson.id
            ? {
                ...item,
                hasTranslatedBlob: true,
                translatedFileName: `SLIDE DICTIONARY - ${item.sourceFileName}`,
                translatedPages,
              }
            : item
        )
      );
    } catch (err) {
      window.alert(`Translation failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setTranslatingLessons((prev) => {
        const next = { ...prev };
        delete next[lesson.id];
        return next;
      });
    }
  };

  const handleResetWorkspace = async () => {
    if (resetting) return;
    setResetting(true);
    try {
      await clearAllPdfBlobs();
      clearAllData();
      try {
        window.localStorage.clear();
      } catch {
        // ignore storage cleanup errors
      }
      // Reload straight to onboarding. Updating React state before reload can
      // flush persistence effects that recreate sd_* keys right after clearing.
      window.location.reload();
    } finally {
      setResetting(false);
    }
  };

  // 1. Onboarding (Name -> From/To Language Pair)
  if (!profile || !profile.onboardingDone) {
    return <OnboardingFlow initialProfile={profile} onComplete={handleCompleteOnboarding} />;
  }

  // 2. Active Split PDF Reader
  const activeLesson = activeLessonId
    ? lessons.find((l) => l.id === activeLessonId) ?? null
    : null;

  if (activeLesson) {
    return (
      <SplitPdfReader
        lesson={activeLesson}
        activeSourceLang={profile.sourceLang}
        activeTargetLang={profile.targetLang}
        glossary={glossary}
        onUpdateLesson={(updated) =>
          setLessons((prev) => prev.map((l) => (l.id === updated.id ? updated : l)))
        }
        onBack={() => setActiveLessonId(null)}
      />
    );
  }

  // 3. Main Workspace (Courses & Lessons)
  return (
    <>
      <WorkspaceView
        profile={profile}
        courses={courses}
        lessons={lessons}
        activeCourseId={activeCourseId}
        onSelectCourse={setActiveCourseId}
        onOpenReader={(lesson) => setActiveLessonId(lesson.id)}
        onOpenAddCourse={() => setCourseModalState({ open: true, editing: null })}
        onOpenEditCourse={(course) => setCourseModalState({ open: true, editing: course })}
        onDeleteCourse={handleDeleteCourse}
        onOpenImportFile={(courseId) => handleOpenDirectImport(courseId, true)}
        onOpenImportLesson={(courseId) => handleOpenDirectImport(courseId, false)}
        onDeleteLesson={handleDeleteLesson}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenReset={() => setResetConfirmOpen(true)}
        translatingLessons={translatingLessons}
        onTranslateLesson={(lesson) => void handleTranslateLesson(lesson)}
      />
      <input
        ref={directImportInputRef}
        type="file"
        accept="application/pdf,.pdf,.ppt,.pptx,application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation"
        className="hidden"
        onChange={(e) => {
          void handleDirectFilesSelected(e.target.files);
        }}
      />

      {courseModalState.open && (
        <CourseModal
          course={courseModalState.editing}
          onClose={() => setCourseModalState({ open: false, editing: null })}
          onSave={handleSaveCourse}
        />
      )}

      {importModalState && (
        <ImportPdfModal
          courseId={importModalState.courseId}
          mode={importModalState.mode}
          defaultSourceLang={profile.sourceLang}
          defaultTargetLang={profile.targetLang}
          onClose={() => setImportModalState(null)}
          onImported={handleImportedLessons}
        />
      )}

      {settingsOpen && (
        <SettingsModal
          profile={profile}
          glossary={glossary}
          onClose={() => setSettingsOpen(false)}
          onSaveProfile={setProfile}
          onSaveGlossary={setGlossary}
          onResetWorkspace={() => {
            setSettingsOpen(false);
            void handleResetWorkspace();
          }}
        />
      )}

      {resetConfirmOpen && (
        <div
          className="fixed inset-0 bg-[rgba(8,15,19,0.78)] backdrop-blur-[6px] flex items-center justify-center p-[18px] z-50"
          onClick={() => {
            if (!resetting) setResetConfirmOpen(false);
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[var(--panel)] text-white w-full max-w-[430px] p-[26px] border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip),0_28px_80px_rgba(0,0,0,0.65)] rounded-[24px]"
          >
            <div className="flex items-center gap-3 mb-3">
              <span className="w-11 h-11 shrink-0 rounded-full grid place-items-center bg-[rgba(255,75,75,0.16)] border-2 border-[var(--red)] text-[#ff9b9b]">
                <RotateCcw size={20} strokeWidth={2.6} />
              </span>
              <h2 className="m-0 text-[21px] font-black">Reset all data?</h2>
            </div>
            <p className="m-0 mb-5 text-[13px] font-bold text-[var(--muted)] leading-[1.55]">
              This permanently deletes every course, lesson, saved PDF, image and setting, and
              returns the app to the welcome screen.
            </p>
            <div className="flex gap-2.5">
              <button
                type="button"
                disabled={resetting}
                onClick={() => setResetConfirmOpen(false)}
                className="sd-btn-alt flex-1 py-2.5 text-[14px] disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={resetting}
                onClick={() => void handleResetWorkspace()}
                className="flex-1 py-2.5 rounded-[14px] bg-[var(--red)] text-white font-black text-[14px] shadow-[0_4px_0_var(--red-lip)] inline-flex items-center justify-center gap-2 disabled:opacity-60"
              >
                {resetting && <Loader2 size={15} strokeWidth={2.8} className="animate-spin" />}
                <span>{resetting ? 'Resetting...' : 'Reset everything'}</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
