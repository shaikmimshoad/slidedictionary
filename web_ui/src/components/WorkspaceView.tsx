import { useEffect, useState } from 'react';
import { ArrowLeft, BookOpen, Languages, Loader2, MoreVertical, Plus, RotateCcw, Settings } from 'lucide-react';
import type { Course, Lesson, UserProfile } from '../types';
import { formatTranslationStatus } from '../utils/translationStatus';

interface WorkspaceViewProps {
  profile: UserProfile;
  courses: Course[];
  lessons: Lesson[];
  activeCourseId: string | null;
  onSelectCourse: (courseId: string | null) => void;
  onOpenReader: (lesson: Lesson) => void;
  onOpenAddCourse: () => void;
  onOpenEditCourse: (course: Course) => void;
  onDeleteCourse: (courseId: string) => void;
  onOpenImportFile: (courseId: string) => void;
  onOpenImportLesson: (courseId: string) => void;
  onDeleteLesson: (lessonId: string) => void;
  onOpenSettings: () => void;
  onOpenReset: () => void;
  translatingLessons: Record<string, { text: string; pct: number }>;
  onTranslateLesson: (lesson: Lesson) => void;
}

const DUO_PAIRS: Array<[string, string]> = [
  ['#58cc02', '#89e219'],
  ['#58a700', '#58cc02'],
  ['#ffc800', '#ff9600'],
  ['#ce82ff', '#a543eb'],
  ['#ff4b4b', '#ff9600'],
  ['#7ed321', '#58cc02'],
];

function courseGradient(hex: string): string {
  const c = String(hex || '#58cc02').trim();
  const m = c.match(/^#([0-9a-f]{6})$/i);
  let h = 95;
  if (m) {
    const n = parseInt(m[1], 16);
    const r = ((n >> 16) & 255) / 255;
    const g = ((n >> 8) & 255) / 255;
    const b = (n & 255) / 255;
    const mx = Math.max(r, g, b);
    const mn = Math.min(r, g, b);
    const d = mx - mn;
    if (d !== 0) {
      if (mx === r) h = (((g - b) / d) % 6) * 60;
      else if (mx === g) h = ((b - r) / d + 2) * 60;
      else h = ((r - g) / d + 4) * 60;
      if (h < 0) h += 360;
    }
  }
  const pair = DUO_PAIRS[Math.abs(Math.round(h / 60)) % DUO_PAIRS.length];
  return `linear-gradient(135deg, ${pair[0]} 0%, ${pair[1]} 100%)`;
}

function getInitials(faculty: string): string {
  const parts = (faculty || '?').trim().split(/\s+/).filter(Boolean);
  return parts.slice(0, 2).map((x) => x[0]?.toUpperCase() ?? '').join('') || '?';
}

export function WorkspaceView({
  profile,
  courses,
  lessons,
  activeCourseId,
  onSelectCourse,
  onOpenReader,
  onOpenAddCourse,
  onOpenEditCourse,
  onDeleteCourse,
  onOpenImportFile,
  onOpenImportLesson,
  onDeleteLesson,
  onOpenSettings,
  onOpenReset,
  translatingLessons,
  onTranslateLesson,
}: WorkspaceViewProps) {
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<{
    kind: 'course' | 'lesson';
    id: string;
    label: string;
  } | null>(null);

  useEffect(() => {
    const close = () => setOpenMenuId(null);
    window.addEventListener('click', close);
    return () => window.removeEventListener('click', close);
  }, []);

  const anyTranslating = Object.keys(translatingLessons).length > 0;
  const activeCourse = activeCourseId
    ? courses.find((c) => c.id === activeCourseId) ?? null
    : null;

  const totalPages = lessons.reduce((acc, l) => acc + l.pageCount, 0);
  const translatedPages = lessons.reduce((acc, l) => acc + Math.min(l.translatedPages, l.pageCount), 0);
  const remainingPages = Math.max(0, totalPages - translatedPages);

  const courseLessons = activeCourse
    ? lessons.filter((l) => l.courseId === activeCourse.id)
    : [];

  return (
    <main className="max-w-[1400px] mx-auto px-4 sm:px-8 pt-7 pb-[52px] min-h-screen">
      {!activeCourse ? (
        <div>
          {/* Home Header */}
          <header className="flex items-center justify-between gap-3.5 flex-wrap pb-[18px] border-b-2 border-[var(--line)]">
            <div className="flex items-center gap-3">
              <img
                src="./assets/logo256.png"
                alt="Slide Dictionary"
                className="w-[42px] h-[42px] rounded-[12px] shrink-0 shadow-[0_3px_0_#263842]"
              />
              <h1 className="m-0 text-[26px] sm:text-[30px] font-black tracking-[-0.4px] text-white">
                Hello, {profile.name}!
              </h1>
            </div>

            <div className="flex items-center gap-2.5 flex-wrap">
              <button
                type="button"
                onClick={onOpenSettings}
                className="sd-btn-alt inline-flex items-center gap-2 px-[18px] py-[11px] text-[15px]"
              >
                <Settings size={17} strokeWidth={2.4} />
                <span>Tools</span>
              </button>
              <button
                type="button"
                onClick={onOpenReset}
                title="Reset all app data"
                className="sd-btn-alt inline-flex items-center gap-2 px-[16px] py-[11px] text-[15px] text-[#ff9b9b] hover:!border-[var(--red)] hover:!text-[#ff4b4b]"
              >
                <RotateCcw size={17} strokeWidth={2.4} />
                <span>Reset</span>
              </button>
              <button
                type="button"
                onClick={onOpenAddCourse}
                className="sd-btn-primary inline-flex items-center gap-2 px-5 py-[13px] text-[15px]"
              >
                <Plus size={18} strokeWidth={3} />
                <span>Add New Course</span>
              </button>
            </div>
          </header>

          {/* Stats Row */}
          <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 mt-6">
            <div className="bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_4px_0_var(--lip)] rounded-[18px] py-4 px-5">
              <b className="block text-[30px] font-black leading-[1.15] tabular-nums text-[var(--accent)]">
                {courses.length}
              </b>
              <span className="block mt-1 text-[var(--muted)] text-[12px] font-extrabold tracking-[0.6px] uppercase">
                Courses
              </span>
            </div>
            <div className="bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_4px_0_var(--lip)] rounded-[18px] py-4 px-5">
              <b className="block text-[30px] font-black leading-[1.15] tabular-nums text-[var(--accent2)]">
                {lessons.length}
              </b>
              <span className="block mt-1 text-[var(--muted)] text-[12px] font-extrabold tracking-[0.6px] uppercase">
                Lessons
              </span>
            </div>
            <div className="bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_4px_0_var(--lip)] rounded-[18px] py-4 px-5">
              <b className="block text-[30px] font-black leading-[1.15] tabular-nums text-[var(--gold)]">
                {translatedPages}
              </b>
              <span className="block mt-1 text-[var(--muted)] text-[12px] font-extrabold tracking-[0.6px] uppercase">
                Pages translated
              </span>
            </div>
            <div className="bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_4px_0_var(--lip)] rounded-[18px] py-4 px-5">
              <b className="block text-[30px] font-black leading-[1.15] tabular-nums text-[var(--orange)]">
                {remainingPages}
              </b>
              <span className="block mt-1 text-[var(--muted)] text-[12px] font-extrabold tracking-[0.6px] uppercase">
                Pages remaining
              </span>
            </div>
          </section>

          {/* Courses Section */}
          <section className="mt-[34px]">
            <h2 className="m-0 font-black text-[21px] text-white">Here are your courses</h2>

            {courses.length === 0 ? (
              <div className="border-2 border-dashed border-[var(--line)] bg-white/[0.02] rounded-[20px] min-h-[132px] flex items-center justify-center text-[var(--muted)] font-bold mt-[22px] p-5 text-center">
                Your courses will appear here.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-[18px] mt-[22px]">
                {courses.map((course) => {
                  const menuOpen = openMenuId === `course-${course.id}`;
                  return (
                    <article
                      key={course.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => onSelectCourse(course.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          onSelectCourse(course.id);
                        }
                      }}
                      className="bg-[var(--panel)] text-white border-2 border-[var(--line)] shadow-[0_5px_0_var(--lip)] rounded-[22px] relative flex flex-col cursor-pointer transition-all duration-150 hover:-translate-y-[3px] hover:border-[var(--accent)] hover:shadow-[0_8px_0_var(--accent-lip)] active:translate-y-[2px] active:shadow-[0_2px_0_var(--lip)]"
                    >
                      {/* Gradient Cover Header */}
                      <div
                        className="relative py-[18px] pl-[18px] pr-[80px] min-h-[106px] flex flex-col justify-center gap-[5px] text-white border-b-2 border-black/15 rounded-t-[20px]"
                        style={{ background: courseGradient(course.accentHex) }}
                      >
                        <h3 className="text-[18px] font-black leading-[1.25] m-0 line-clamp-2 drop-shadow-[0_2px_0_rgba(0,0,0,0.18)]">
                          {course.name}
                        </h3>
                        <div className="text-[13px] font-bold opacity-95 truncate">
                          {course.faculty}
                        </div>
                        <div className="absolute right-[14px] top-1/2 -translate-y-1/2 w-[58px] h-[58px] border-[3px] border-white rounded-full bg-[var(--accent)] grid place-items-center text-[19px] font-black text-white shadow-[0_3px_0_rgba(0,0,0,0.25)] overflow-hidden">
                          {course.facultyImage ? (
                            <img
                              src={course.facultyImage}
                              alt={course.faculty}
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            getInitials(course.faculty)
                          )}
                        </div>
                      </div>

                      {/* Cover Body */}
                      <div
                        className={`h-[144px] bg-[var(--bg)] grid place-items-center overflow-hidden ${
                          course.coverImage ? '' : 'px-[18px]'
                        }`}
                      >
                        {course.coverImage ? (
                          <img
                            src={course.coverImage}
                            alt={`${course.name} cover`}
                            className="w-full h-full object-cover"
                          />
                        ) : (
                          <strong className="text-[var(--muted)] text-[17px] font-extrabold text-center leading-[1.35]">
                            {course.name}
                          </strong>
                        )}
                      </div>

                      {/* Card Footer */}
                      <div className="h-[52px] border-t-2 border-[var(--line)] bg-[var(--panel2)] flex justify-end items-center px-3 rounded-b-[20px] relative">
                        <div className="relative flex items-center justify-center">
                          <button
                            type="button"
                            aria-label="Course options"
                            onClick={(e) => {
                              e.stopPropagation();
                              setOpenMenuId(menuOpen ? null : `course-${course.id}`);
                            }}
                            className="w-[34px] h-[34px] rounded-[10px] grid place-items-center text-[var(--muted)] hover:bg-white/[0.08] hover:text-white"
                          >
                            <MoreVertical size={18} />
                          </button>

                          {menuOpen && (
                            <div
                              onClick={(e) => e.stopPropagation()}
                              className="absolute right-0 bottom-[42px] bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_6px_0_var(--lip),0_16px_36px_rgba(0,0,0,0.5)] w-[196px] p-1.5 rounded-[16px] z-30"
                            >
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  onSelectCourse(course.id);
                                }}
                                className="block w-full py-2.5 px-3 text-left rounded-[10px] text-white font-bold text-[13.5px] hover:bg-[var(--panel2)] hover:text-[var(--accent2)]"
                              >
                                Open Course
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  onOpenEditCourse(course);
                                }}
                                className="block w-full py-2.5 px-3 text-left rounded-[10px] text-white font-bold text-[13.5px] hover:bg-[var(--panel2)] hover:text-[var(--accent2)]"
                              >
                                Edit Course
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setOpenMenuId(null);
                                  setConfirmDelete({
                                    kind: 'course',
                                    id: course.id,
                                    label: course.name,
                                  });
                                }}
                                className="block w-full py-2.5 px-3 text-left rounded-[10px] text-[#ff8a8a] font-bold text-[13.5px] hover:bg-[var(--panel2)] hover:text-[#ff4b4b]"
                              >
                                Delete Course
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      ) : (
        <div>
          {/* Course Header matching #coursePage .course-header */}
          <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mt-1 mb-6 pt-1.5 pb-[18px] border-b-2 border-[var(--line)]">
            <button
              type="button"
              onClick={() => onSelectCourse(null)}
              className="sd-btn-alt inline-flex items-center gap-2.5 py-2 pr-[18px] pl-2.5 text-[14px] w-fit shrink-0 group"
            >
              <span className="grid place-items-center w-7 h-7 rounded-[10px] bg-[rgba(88,204,2,0.16)] text-[var(--accent2)] group-hover:bg-[var(--accent)] group-hover:text-white transition-colors">
                <ArrowLeft size={16} strokeWidth={2.6} />
              </span>
              <span>Back to Courses</span>
            </button>

            <div className="min-w-0 flex-1 flex items-center gap-3">
              {activeCourse.facultyImage ? (
                <img
                  src={activeCourse.facultyImage}
                  alt={activeCourse.faculty}
                  className="w-12 h-12 shrink-0 rounded-full object-cover border-2 border-[var(--accent)] shadow-[0_3px_0_var(--lip)]"
                />
              ) : (
                <div className="w-12 h-12 shrink-0 rounded-full grid place-items-center bg-[rgba(88,204,2,0.16)] border-2 border-[var(--accent)] text-[var(--accent2)] text-[15px] font-black">
                  {getInitials(activeCourse.faculty)}
                </div>
              )}
              <div className="min-w-0 flex-1">
                <h1 className="m-0 text-[26px] sm:text-[30px] font-black leading-[1.2] tracking-[-0.4px] text-white truncate">
                  {activeCourse.name}
                </h1>
                <p className="mt-1 mb-0 text-[var(--muted)] font-bold text-[14px] truncate">
                  {activeCourse.faculty}
                </p>
              </div>
            </div>
          </header>

          {/* Lessons Section */}
          <section className="mt-[28px]">
            <div className="flex items-center justify-between gap-3.5 flex-wrap">
              <h2 className="m-0 font-black text-[21px] text-white">Here are your lessons</h2>
              <div className="flex items-center gap-2.5 flex-wrap">
                <button
                  type="button"
                  onClick={() => onOpenImportFile(activeCourse.id)}
                  title="Choose one or many PDF, PPT, or PPTX files at once"
                  className="sd-btn-alt inline-flex items-center gap-2 px-[18px] py-[11px] text-[14.5px]"
                >
                  <Plus size={17} strokeWidth={2.8} />
                  <span>Import file</span>
                </button>
                <button
                  type="button"
                  onClick={() => onOpenImportLesson(activeCourse.id)}
                  title="Add one lesson with its translated copy"
                  className="sd-btn-alt inline-flex items-center gap-2 px-[18px] py-[11px] text-[14.5px]"
                >
                  <BookOpen size={17} strokeWidth={2.6} />
                  <span>Import lesson</span>
                </button>
              </div>
            </div>

            {courseLessons.length === 0 ? (
              <div className="border-2 border-dashed border-[var(--line)] bg-white/[0.02] rounded-[20px] min-h-[132px] flex items-center justify-center text-[var(--muted)] font-bold mt-[22px] p-5 text-center">
                No lessons yet. Import a lesson to get started.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-[18px] mt-[22px]">
                {courseLessons.map((lesson) => {
                  const pct =
                    lesson.pageCount > 0
                      ? Math.round((Math.min(lesson.translatedPages, lesson.pageCount) / lesson.pageCount) * 100)
                      : 0;
                  const remaining = Math.max(0, lesson.pageCount - lesson.translatedPages);
                  const hasTranslated =
                    lesson.kind === 'sample' || Boolean(lesson.hasTranslatedBlob) || lesson.translatedPages > 0;
                  const menuOpen = openMenuId === `lesson-${lesson.id}`;
                  const translating = translatingLessons[lesson.id];
                  const canTranslate = lesson.kind === 'pdf' && Boolean(lesson.hasOriginalBlob);

                  return (
                    <div
                      key={lesson.id}
                      className="flex flex-col border-2 border-[var(--line)] shadow-[0_5px_0_var(--lip)] rounded-[22px] bg-[var(--panel)] overflow-visible transition-colors hover:border-[#4f6470]"
                    >
                      <article className="px-[18px] pt-[18px] pb-[14px] flex flex-col gap-3.5 min-h-[126px] flex-1">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0 flex-1">
                            <h3 className="m-0 text-[17.5px] font-extrabold leading-[1.3] text-white break-words">
                              {lesson.title}
                            </h3>
                            <p className="mt-1 mb-0 text-[var(--muted)] text-[12.5px] font-bold break-all">
                              {lesson.sourceFileName}
                            </p>
                          </div>

                          <div className="relative shrink-0 -mt-1 -mr-1">
                            <button
                              type="button"
                              aria-label="Lesson options"
                              onClick={(e) => {
                                e.stopPropagation();
                                setOpenMenuId(menuOpen ? null : `lesson-${lesson.id}`);
                              }}
                              className="w-[34px] h-[34px] rounded-[10px] grid place-items-center text-[var(--muted)] hover:bg-white/[0.08] hover:text-white"
                            >
                              <MoreVertical size={18} />
                            </button>

                            {menuOpen && (
                              <div
                                onClick={(e) => e.stopPropagation()}
                                className="absolute right-0 top-[36px] bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_6px_0_var(--lip),0_16px_36px_rgba(0,0,0,0.5)] w-[200px] p-1.5 rounded-[16px] z-30"
                              >
                                {canTranslate && (
                                  <button
                                    type="button"
                                    disabled={anyTranslating}
                                    title={anyTranslating ? 'Wait for the current translation to finish' : undefined}
                                    onClick={() => {
                                      setOpenMenuId(null);
                                      onTranslateLesson(lesson);
                                    }}
                                    className="block w-full py-2.5 px-3 text-left rounded-[10px] text-white font-bold text-[13.5px] hover:bg-[var(--panel2)] hover:text-[var(--accent2)] disabled:opacity-45"
                                  >
                                    {hasTranslated ? 'Translate again' : 'Translate with model'}
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => {
                                    setOpenMenuId(null);
                                    setConfirmDelete({
                                      kind: 'lesson',
                                      id: lesson.id,
                                      label: lesson.title,
                                    });
                                  }}
                                  className="block w-full py-2.5 px-3 text-left rounded-[10px] text-[#ff8a8a] font-bold text-[13.5px] hover:bg-[var(--panel2)] hover:text-[#ff4b4b]"
                                >
                                  Delete lesson
                                </button>
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-2 items-center mt-auto">
                          <button
                            type="button"
                            onClick={() => onOpenReader(lesson)}
                            className="sd-btn-primary inline-flex items-center gap-2 text-[13.5px] py-[9px] px-[18px] rounded-[14px]"
                          >
                            <BookOpen size={16} strokeWidth={2.4} />
                            <span>Read</span>
                          </button>
                          {canTranslate && !hasTranslated && (
                            <button
                              type="button"
                              disabled={anyTranslating}
                              title={anyTranslating && !translating ? 'Wait for the current translation to finish' : undefined}
                              onClick={() => onTranslateLesson(lesson)}
                              className="sd-btn-alt inline-flex items-center gap-2 text-[13.5px] py-[9px] px-[16px] rounded-[14px] disabled:opacity-45 disabled:cursor-not-allowed"
                            >
                              {translating ? (
                                <Loader2 size={16} strokeWidth={2.5} className="animate-spin" />
                              ) : (
                                <Languages size={16} strokeWidth={2.5} />
                              )}
                              <span>{translating ? 'Translating...' : 'Translate'}</span>
                            </button>
                          )}
                        </div>
                      </article>

                      {/* Bottom Progress Bar */}
                      <div className="bg-[var(--panel2)] border-t-2 border-[var(--line)] rounded-b-[20px] px-[18px] pt-3 pb-[14px]">
                        <div className="h-3 bg-[#2b3e48] rounded-full mb-[7px] overflow-hidden">
                          <div
                            className={`h-full rounded-full bg-[var(--accent)] shadow-[inset_0_3px_0_rgba(255,255,255,0.28)] transition-[width] duration-300 ${
                              translating ? 'sd-progress-stripes' : ''
                            }`}
                            style={{
                              width: `${
                                translating
                                  ? Math.max(8, Math.min(100, translating.pct))
                                  : Math.max(0, Math.min(100, pct))
                              }%`,
                            }}
                          />
                        </div>
                        {translating ? (() => {
                          const status = formatTranslationStatus(translating.text, translating.pct);
                          const displayPct = Math.round(Math.max(0, Math.min(100, translating.pct)));
                          return (
                            <div className="flex items-center justify-between gap-2 text-[12px] font-bold">
                              <span className="inline-flex items-center gap-1.5 text-[var(--accent2)] min-w-0 truncate">
                                <Loader2 size={13} strokeWidth={2.8} className="animate-spin shrink-0" />
                                <span className="inline-flex items-center">
                                  {status.label}
                                  <span className="sd-dots" aria-hidden="true">
                                    <span /><span /><span />
                                  </span>
                                </span>
                                <span className="text-[var(--muted)] truncate">
                                  · {status.pageInfo ? `${status.pageInfo} · ` : ''}{status.detail}
                                </span>
                              </span>
                              <span className="shrink-0 text-[var(--accent2)] tabular-nums">
                                {displayPct > 0 ? `${displayPct}%` : ''}
                              </span>
                            </div>
                          );
                        })() : (
                          <small className="text-[12px] font-bold text-[var(--muted)] block break-words">
                            {hasTranslated
                              ? `${lesson.translatedPages} pages translated · ${remaining} pages remaining · ${pct}%`
                              : 'Not translated yet'}
                          </small>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {/* Delete confirmation modal matching #deleteModal */}
      {confirmDelete && (
        <div
          className="fixed inset-0 bg-[rgba(8,15,19,0.78)] backdrop-blur-[6px] flex items-center justify-center p-[18px] z-50"
          onClick={() => setConfirmDelete(null)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[var(--panel)] text-white w-full max-w-[440px] p-[26px] border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip),0_28px_80px_rgba(0,0,0,0.65)] rounded-[24px]"
          >
            <div className="flex justify-between items-center mb-4">
              <h2 className="m-0 text-[22px] font-black">Delete?</h2>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setConfirmDelete(null)}
                className="bg-[var(--panel2)] text-[var(--muted)] border-2 border-[var(--line)] rounded-[12px] w-[38px] h-[38px] text-[22px] font-extrabold grid place-items-center hover:text-white hover:border-[var(--accent)]"
              >
                ×
              </button>
            </div>
            <p className="leading-[1.6] text-[var(--muted)] mb-5 font-bold">
              Delete <strong className="text-white">{confirmDelete.label}</strong>?
            </p>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setConfirmDelete(null)}
                className="sd-btn-alt flex-1 py-3 px-4 rounded-[14px] text-[15px]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  if (confirmDelete.kind === 'course') onDeleteCourse(confirmDelete.id);
                  else onDeleteLesson(confirmDelete.id);
                  setConfirmDelete(null);
                }}
                className="flex-1 py-3 px-4 rounded-[14px] bg-[var(--red)] text-white font-black text-[15px] shadow-[0_4px_0_var(--red-lip)] active:translate-y-[3px] active:shadow-[0_1px_0_var(--red-lip)]"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
