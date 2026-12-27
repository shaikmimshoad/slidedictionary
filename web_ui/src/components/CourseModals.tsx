import { useRef, useState, type FormEvent } from 'react';
import { formatTranslationStatus } from '../utils/translationStatus';
import {
  BookOpenCheck,
  Check,
  FileText,
  ImagePlus,
  Languages,
  Loader2,
  Plus,
  RotateCcw,
  Trash2,
  X,
} from 'lucide-react';
import {
  getLanguageByCode,
  SOURCE_LANGUAGE_OPTIONS,
  TARGET_LANGUAGE_OPTIONS,
} from '../data/languages';
import { isDesktopBridgeConnected, translateLessonOffline } from '../services/desktopBridge';
import type { Course, LanguageCode, Lesson, UserProfile } from '../types';
import { pdfStorageKey, savePdfBlob } from '../utils/pdfDb';
import { detectPdfLanguage, getPdfPageCount } from '../utils/pdfTools';

const COURSE_COLORS = ['#58cc02', '#58a700', '#ffc800', '#ce82ff', '#ff4b4b', '#7ed321'];

function loadImageElement(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('Could not load that image.'));
    img.src = src;
  });
}

async function optimizeImageFile(file: File, maxWidth: number, maxHeight: number): Promise<string> {
  if (!file.type.startsWith('image/')) {
    throw new Error('Please choose an image file.');
  }
  const dataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(reader.error ?? new Error('Could not read that image.'));
    reader.readAsDataURL(file);
  });
  const img = await loadImageElement(dataUrl);
  const width = img.naturalWidth || maxWidth;
  const height = img.naturalHeight || maxHeight;
  const scale = Math.min(1, maxWidth / width, maxHeight / height);
  const targetW = Math.max(1, Math.round(width * scale));
  const targetH = Math.max(1, Math.round(height * scale));
  const canvas = document.createElement('canvas');
  canvas.width = targetW;
  canvas.height = targetH;
  const ctx = canvas.getContext('2d');
  if (!ctx) return dataUrl;
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, targetW, targetH);
  ctx.drawImage(img, 0, 0, targetW, targetH);
  return canvas.toDataURL('image/jpeg', 0.82);
}

interface CourseModalProps {
  course: Course | null;
  onClose: () => void;
  onSave: (data: {
    name: string;
    faculty: string;
    code: string;
    accentHex: string;
    coverImage: string;
    facultyImage: string;
  }) => void;
}

export function CourseModal({ course, onClose, onSave }: CourseModalProps) {
  const [name, setName] = useState(course?.name ?? '');
  const [faculty, setFaculty] = useState(course?.faculty ?? '');
  const [accentHex, setAccentHex] = useState(course?.accentHex ?? COURSE_COLORS[0]);
  const [coverImage, setCoverImage] = useState(course?.coverImage ?? '');
  const [facultyImage, setFacultyImage] = useState(course?.facultyImage ?? '');
  const [imageBusy, setImageBusy] = useState<'cover' | 'faculty' | ''>('');
  const [imageError, setImageError] = useState('');
  const coverInputRef = useRef<HTMLInputElement>(null);
  const facultyInputRef = useRef<HTMLInputElement>(null);

  const handlePickImage = async (kind: 'cover' | 'faculty', file: File | undefined) => {
    if (!file) return;
    setImageError('');
    setImageBusy(kind);
    try {
      const dataUrl =
        kind === 'cover'
          ? await optimizeImageFile(file, 720, 420)
          : await optimizeImageFile(file, 220, 220);
      if (kind === 'cover') setCoverImage(dataUrl);
      else setFacultyImage(dataUrl);
    } catch (err) {
      setImageError(err instanceof Error ? err.message : 'Could not read that image.');
    } finally {
      setImageBusy('');
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !faculty.trim() || imageBusy) return;
    onSave({
      name: name.trim(),
      faculty: faculty.trim(),
      code: course?.code ?? '',
      accentHex,
      coverImage,
      facultyImage,
    });
  };

  return (
    <div
      className="fixed inset-0 bg-[rgba(8,15,19,0.78)] backdrop-blur-[6px] flex items-center justify-center p-[18px] z-50"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[var(--panel)] text-white w-full max-w-[540px] max-h-[92vh] overflow-auto border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip),0_28px_80px_rgba(0,0,0,0.65)] rounded-[24px]"
      >
        <div className="flex justify-between items-center px-[26px] pt-[22px] pb-4 border-b-2 border-[var(--line)]">
          <div className="flex items-center gap-3.5">
            <span className="grid place-items-center w-[46px] h-[46px] rounded-[14px] bg-[rgba(88,204,2,0.16)] border-2 border-[var(--accent)] text-[var(--accent2)]">
              <BookOpenCheck size={22} strokeWidth={2.2} />
            </span>
            <div>
              <h2 className="m-0 text-[22px] font-black">
                {course ? 'Edit Course' : 'Add New Course'}
              </h2>
              <p className="m-0 mt-0.5 text-[13px] text-[var(--muted)] font-bold">
                Keep its lessons together.
              </p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="bg-[var(--panel2)] text-[var(--muted)] border-2 border-[var(--line)] rounded-[12px] w-[38px] h-[38px] text-[24px] font-extrabold grid place-items-center hover:text-white hover:border-[var(--accent)]"
          >
            ×
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="px-[26px] pt-5 pb-2 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label className="block text-[13.5px] font-extrabold text-[#e2eff5] mb-2">
                  Course Name <span className="text-[var(--red)] font-black">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Computer Fundamentals"
                  className="w-full px-3.5 py-3 bg-[var(--bg)] text-white border-2 border-[var(--line)] rounded-[14px] outline-none focus:border-[var(--accent)]"
                />
              </div>
              <div>
                <label className="block text-[13.5px] font-extrabold text-[#e2eff5] mb-2">
                  Faculty Name <span className="text-[var(--red)] font-black">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={faculty}
                  onChange={(e) => setFaculty(e.target.value)}
                  placeholder="e.g. Dr. Rahman"
                  className="w-full px-3.5 py-3 bg-[var(--bg)] text-white border-2 border-[var(--line)] rounded-[14px] outline-none focus:border-[var(--accent)]"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              {/* Subject / course cover image */}
              <div className="rounded-[16px] border-2 border-[var(--line)] bg-[var(--bg)] p-3.5">
                <label className="block text-[13px] font-extrabold text-[#e2eff5] mb-2">
                  Subject / Course Image{' '}
                  <span className="text-[11px] font-extrabold text-[var(--muted)]">Optional</span>
                </label>
                <input
                  ref={coverInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    void handlePickImage('cover', e.target.files?.[0]);
                    e.target.value = '';
                  }}
                />
                {coverImage ? (
                  <img
                    src={coverImage}
                    alt="Course subject cover preview"
                    className="w-full h-[104px] object-cover rounded-[12px] border-2 border-[var(--line)] mb-2.5"
                  />
                ) : (
                  <div className="w-full h-[104px] rounded-[12px] border-2 border-dashed border-[var(--line)] mb-2.5 grid place-items-center text-[var(--muted)]">
                    <ImagePlus size={26} strokeWidth={2.2} />
                  </div>
                )}
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={imageBusy !== ''}
                    onClick={() => coverInputRef.current?.click()}
                    className="sd-btn-alt flex-1 py-2 px-3 text-[12.5px] disabled:opacity-50"
                  >
                    {imageBusy === 'cover'
                      ? 'Loading...'
                      : coverImage
                        ? 'Change image'
                        : 'Choose image'}
                  </button>
                  {coverImage && (
                    <button
                      type="button"
                      aria-label="Remove subject image"
                      disabled={imageBusy !== ''}
                      onClick={() => setCoverImage('')}
                      className="sd-btn-alt px-2.5 py-2 text-[#ff9b9b] hover:!border-[var(--red)] hover:!text-[#ff4b4b] disabled:opacity-50"
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              </div>

              {/* Faculty image */}
              <div className="rounded-[16px] border-2 border-[var(--line)] bg-[var(--bg)] p-3.5">
                <label className="block text-[13px] font-extrabold text-[#e2eff5] mb-2">
                  Faculty Image{' '}
                  <span className="text-[11px] font-extrabold text-[var(--muted)]">Optional</span>
                </label>
                <input
                  ref={facultyInputRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => {
                    void handlePickImage('faculty', e.target.files?.[0]);
                    e.target.value = '';
                  }}
                />
                <div className="w-full h-[104px] mb-2.5 grid place-items-center">
                  {facultyImage ? (
                    <img
                      src={facultyImage}
                      alt="Faculty preview"
                      className="w-[96px] h-[96px] rounded-full object-cover border-[3px] border-white shadow-[0_3px_0_rgba(0,0,0,0.25)]"
                    />
                  ) : (
                    <div className="w-[96px] h-[96px] rounded-full border-2 border-dashed border-[var(--line)] grid place-items-center text-[var(--muted)]">
                      <ImagePlus size={26} strokeWidth={2.2} />
                    </div>
                  )}
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={imageBusy !== ''}
                    onClick={() => facultyInputRef.current?.click()}
                    className="sd-btn-alt flex-1 py-2 px-3 text-[12.5px] disabled:opacity-50"
                  >
                    {imageBusy === 'faculty'
                      ? 'Loading...'
                      : facultyImage
                        ? 'Change image'
                        : 'Choose image'}
                  </button>
                  {facultyImage && (
                    <button
                      type="button"
                      aria-label="Remove faculty image"
                      disabled={imageBusy !== ''}
                      onClick={() => setFacultyImage('')}
                      className="sd-btn-alt px-2.5 py-2 text-[#ff9b9b] hover:!border-[var(--red)] hover:!text-[#ff4b4b] disabled:opacity-50"
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              </div>
            </div>
            {imageError && (
              <p className="text-[#ff7777] text-[12.5px] font-bold m-0">{imageError}</p>
            )}

            <div className="pb-2">
              <label className="block text-[13.5px] font-extrabold text-[#e2eff5] mb-2">
                Card Color
              </label>
              <div className="flex items-center gap-2.5">
                {COURSE_COLORS.map((color) => (
                  <button
                    key={color}
                    type="button"
                    aria-label={`Color ${color}`}
                    onClick={() => setAccentHex(color)}
                    className={`w-9 h-9 rounded-full border-2 transition-transform ${
                      accentHex === color ? 'border-white scale-110' : 'border-transparent opacity-80 hover:opacity-100'
                    }`}
                    style={{ backgroundColor: color }}
                  />
                ))}
              </div>
            </div>
          </div>

          <div className="px-[26px] pt-4 pb-[22px] border-t-2 border-[var(--line)] bg-[var(--panel2)]">
            <button
              type="submit"
              disabled={imageBusy !== ''}
              className="sd-btn-primary w-full min-h-[48px] text-[15.5px]"
            >
              {course ? 'Save Changes' : 'Create Course'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

type ImportItemStatus = 'ready' | 'translating' | 'translated' | 'error';

interface ImportItem {
  uid: string;
  file: File;
  buffer: ArrayBuffer;
  pageCount: number;
  detectedLang: LanguageCode;
  translatedFile?: File;
  translatedBuffer?: ArrayBuffer;
  translatedPageCount?: number;
  translatedByModel?: boolean;
  status: ImportItemStatus;
  progressText?: string;
  progressPct?: number;
  error?: string;
}

export type ImportMode = 'files' | 'lesson';

interface ImportPdfModalProps {
  courseId: string;
  mode: ImportMode;
  defaultSourceLang: LanguageCode;
  defaultTargetLang: LanguageCode;
  onClose: () => void;
  onImported: (lessons: Lesson[]) => void;
}

export function ImportPdfModal({
  courseId,
  mode,
  defaultSourceLang,
  defaultTargetLang,
  onClose,
  onImported,
}: ImportPdfModalProps) {
  const isFilesMode = mode === 'files';
  const origInputRef = useRef<HTMLInputElement>(null);
  const transInputRef = useRef<HTMLInputElement>(null);

  const [items, setItems] = useState<ImportItem[]>([]);
  const [picking, setPicking] = useState(false);
  const [translating, setTranslating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const locked = translating || busy || picking;

  const updateItem = (uid: string, patch: Partial<ImportItem>) => {
    setItems((prev) => prev.map((item) => (item.uid === uid ? { ...item, ...patch } : item)));
  };

  const handlePickOriginals = async (files: File[]) => {
    if (!files.length) return;
    setError('');
    setPicking(true);
    try {
      const pdfFiles = files.filter(
        (file) => file.type === 'application/pdf' || /\.pdf$/i.test(file.name)
      );
      const skipped = files.length - pdfFiles.length;
      const selectedFiles = isFilesMode ? pdfFiles : pdfFiles.slice(0, 1);
      const loaded: ImportItem[] = [];
      const failures: string[] = [];
      for (const file of selectedFiles) {
        try {
          const buf = await file.arrayBuffer();
          const info = await detectPdfLanguage(buf);
          loaded.push({
            uid: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 7)}`,
            file,
            buffer: buf,
            pageCount: Math.max(1, info.pageCount),
            detectedLang: defaultSourceLang === 'auto' ? info.language : defaultSourceLang,
            status: 'ready',
            progressPct: 0,
          });
        } catch {
          failures.push(file.name);
        }
      }
      if (isFilesMode) {
        setItems((prev) => {
          const seen = new Set(prev.map((it) => `${it.file.name}:${it.file.size}:${it.file.lastModified}`));
          const additions = loaded.filter(
            (it) => !seen.has(`${it.file.name}:${it.file.size}:${it.file.lastModified}`)
          );
          return [...prev, ...additions];
        });
      } else {
        // "Import lesson" works with one file at a time; choosing again replaces it.
        setItems(loaded.slice(0, 1));
      }
      const notes: string[] = [];
      if (skipped > 0) notes.push(`${skipped} non-PDF file(s) were skipped.`);
      if (failures.length > 0) notes.push(`Could not read: ${failures.join(', ')}`);
      if (notes.length > 0) setError(notes.join(' '));
    } catch {
      setError('Could not read those PDF files.');
    } finally {
      setPicking(false);
    }
  };

  const handleRemoveItem = (uid: string) => {
    if (locked) return;
    setItems((prev) => prev.filter((item) => item.uid !== uid));
  };

  const handleTranslateAll = async () => {
    if (!items.length || locked) return;
    if (!isDesktopBridgeConnected()) {
      setError('Offline translation engine is not connected. Open this app through Slide Dictionary.');
      return;
    }
    const targets = items.every((it) => it.translatedByModel)
      ? items
      : items.filter((it) => !it.translatedByModel);
    if (!targets.length) return;
    setError('');
    setTranslating(true);
    const failed: string[] = [];

    for (const target of targets) {
      const uid = target.uid;
      updateItem(uid, {
        status: 'translating',
        progressText: 'Starting offline translation...',
        progressPct: 0,
        error: undefined,
      });
      try {
        const result = await translateLessonOffline(
          {
            lessonId: `import-${uid}`,
            originalFileName: target.file.name,
            originalBuffer: target.buffer,
            sourceLang: target.detectedLang,
            targetLang: defaultTargetLang,
            glossary: [],
          },
          (progress) => {
            const text = progress.text || 'Translating with offline model...';
            let pct = typeof progress.pct === 'number' ? progress.pct : 0;
            if ((!pct || pct <= 0) && progress.done && progress.total) {
              pct = Math.round((progress.done / progress.total) * 100);
            }
            updateItem(uid, {
              progressText: text,
              progressPct: Math.max(0, Math.min(100, pct)),
            });
          }
        );
        if (!result.ok || !result.translatedBuffer) {
          throw new Error(result.message || 'Translation failed.');
        }
        const translatedBuffer = result.translatedBuffer;
        const translatedName = `SLIDE DICTIONARY - ${target.file.name}`;
        // Use the backend's page count (or the original's). Do not run text
        // extraction on the generated PDF here: it is only needed for language
        // detection on originals, and can be slow on font-heavy translated files.
        const pageCount =
          result.translatedPages && result.translatedPages > 0
            ? result.translatedPages
            : target.pageCount;
        updateItem(uid, {
          translatedBuffer,
          translatedFile: new File([translatedBuffer], translatedName, {
            type: 'application/pdf',
          }),
          translatedPageCount: pageCount,
          translatedByModel: true,
          status: 'translated',
          progressText: 'Translation complete.',
          progressPct: 100,
          error: undefined,
        });
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        failed.push(`${target.file.name}: ${msg}`);
        updateItem(uid, {
          status: 'error',
          error: msg,
          progressText: `Translation failed: ${msg}`,
          progressPct: 0,
        });
      }
    }

    setTranslating(false);
    if (failed.length > 0) {
      setError(`Translation failed for ${failed.length} file(s): ${failed.join(' | ')}`);
    }
  };

  const handlePickTranslated = async (file: File | undefined) => {
    if (!file || items.length !== 1 || locked) return;
    setError('');
    const uid = items[0].uid;
    try {
      const buf = await file.arrayBuffer();
      let pageCount = items[0]?.pageCount ?? 1;
      try {
        const counted = await getPdfPageCount(buf.slice(0));
        if (counted > 0) pageCount = counted;
      } catch {
        // Fall back to the original page count; the reader can still open it.
      }
      updateItem(uid, {
        translatedFile: file,
        translatedBuffer: buf,
        translatedPageCount: Math.max(1, pageCount),
        translatedByModel: false,
        status: 'translated',
        error: undefined,
        progressText: undefined,
        progressPct: 100,
      });
    } catch {
      setError('Could not read that translated PDF file.');
    }
  };

  const handleImport = async () => {
    if (!items.length || locked) return;
    setBusy(true);
    setError('');
    try {
      const created: Lesson[] = [];
      for (const item of items) {
        const id = `lesson-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
        await savePdfBlob(pdfStorageKey(id, 'original'), item.buffer);
        if (item.translatedBuffer) {
          await savePdfBlob(pdfStorageKey(id, 'translated'), item.translatedBuffer);
        }
        created.push({
          id,
          courseId,
          title: item.file.name.replace(/\.pdf$/i, ''),
          sourceFileName: item.file.name,
          translatedFileName: item.translatedFile?.name,
          sourceLang: item.detectedLang,
          targetLang: defaultTargetLang,
          pageCount: item.pageCount,
          translatedPages: item.translatedBuffer
            ? Math.min(item.translatedPageCount || item.pageCount, item.pageCount)
            : 0,
          kind: 'pdf',
          hasOriginalBlob: true,
          hasTranslatedBlob: Boolean(item.translatedBuffer),
          addedAt: Date.now(),
          lastReadPage: 0,
        });
      }
      onImported(created);
    } catch (err) {
      setError(
        `Could not save the imported lesson(s): ${err instanceof Error ? err.message : String(err)}`
      );
      setBusy(false);
    }
  };

  const single = items.length === 1;
  const allModelTranslated = items.length > 0 && items.every((it) => it.translatedByModel);
  const failedCount = items.filter((it) => it.status === 'error').length;

  return (
    <div
      className="fixed inset-0 bg-[rgba(8,15,19,0.78)] backdrop-blur-[6px] flex items-center justify-center p-[18px] z-50"
      onClick={() => {
        if (!locked) onClose();
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[var(--panel)] text-white w-full max-w-[560px] max-h-[92vh] overflow-auto p-[26px] border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip),0_28px_80px_rgba(0,0,0,0.65)] rounded-[24px]"
      >
        <div className="flex justify-between items-center mb-4">
          <h2 className="m-0 text-[22px] font-black">{isFilesMode ? 'Import files' : 'Import lesson'}</h2>
          <button
            type="button"
            aria-label="Close"
            disabled={locked}
            onClick={onClose}
            className="bg-[var(--panel2)] text-[var(--muted)] border-2 border-[var(--line)] rounded-[12px] w-[38px] h-[38px] text-[24px] font-extrabold grid place-items-center hover:text-white hover:border-[var(--accent)] disabled:opacity-40"
          >
            ×
          </button>
        </div>

        <p className="text-[12.5px] font-bold text-[var(--muted)] leading-[1.55] mb-5">
          {isFilesMode
            ? 'Choose one or many PDF files at once. Add them to this course and translate them whenever you want from their lesson cards, or translate all now with the offline model.'
            : 'Choose the file you want to study, then add its translated copy. You can also translate it with the offline model now or later from its lesson card.'}
        </p>

        <div className="flex flex-col gap-[18px] mb-5">
          {/* Step 1 */}
          <div className="relative flex gap-3.5 items-start">
            <div className="absolute left-[17px] top-10 bottom-[-16px] w-[3px] rounded bg-[var(--line)]" />
            <div
              className={`shrink-0 w-9 h-9 rounded-full grid place-items-center border-2 font-black z-[1] ${
                items.length > 0
                  ? 'bg-[var(--accent)] border-[var(--accent-lip)] text-white'
                  : 'bg-[var(--bg)] border-[var(--accent)] text-white shadow-[0_0_0_4px_rgba(88,204,2,0.22)]'
              }`}
            >
              {items.length > 0 ? <Check size={18} strokeWidth={3.2} /> : '1'}
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 text-[14px] font-extrabold mb-2 flex-wrap">
                <span>{isFilesMode ? 'Your files to study' : 'Your file to study'}</span>
                <span className="text-[var(--red)] font-black">*</span>
                {items.length > 1 && (
                  <span className="text-[11px] font-extrabold text-[var(--accent2)] bg-[rgba(88,204,2,0.12)] border border-[var(--accent)] rounded-full px-2 py-0.5">
                    {items.length} files selected
                  </span>
                )}
              </div>
              <input
                ref={origInputRef}
                type="file"
                accept="application/pdf,.pdf"
                multiple={isFilesMode}
                className="hidden"
                onChange={(e) => {
                  const picked = Array.from(e.target.files ?? []);
                  e.target.value = '';
                  void handlePickOriginals(picked);
                }}
              />
              <button
                type="button"
                disabled={locked}
                onClick={() => origInputRef.current?.click()}
                className={`w-full min-h-[50px] px-4 py-3 rounded-[16px] border-2 font-extrabold flex items-center gap-2.5 transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
                  items.length > 0
                    ? 'border-[var(--accent)] border-solid bg-[rgba(88,204,2,0.14)] text-white justify-center'
                    : 'border-dashed border-[var(--accent)] bg-[rgba(88,204,2,0.08)] text-[var(--accent2)] justify-center hover:bg-[rgba(88,204,2,0.14)]'
                }`}
              >
                {picking ? (
                  <Loader2 size={18} strokeWidth={2.8} className="animate-spin" />
                ) : (
                  <Plus size={18} strokeWidth={3} />
                )}
                <span>
                  {picking
                    ? 'Reading PDFs...'
                    : items.length > 0
                      ? isFilesMode
                        ? 'Add more PDFs'
                        : 'Change file'
                      : isFilesMode
                        ? 'Choose PDF files — select multiple at once'
                        : 'Choose PDF file'}
                </span>
              </button>

              {items.length > 0 && (
                <div className="mt-2.5 max-h-[210px] overflow-y-auto rounded-[16px] border-2 border-[var(--line)] bg-[var(--bg)] divide-y divide-[var(--line)]">
                  {items.map((item) => {
                    const isTranslating = item.status === 'translating';
                    const translated = Boolean(item.translatedBuffer);
                    return (
                      <div key={item.uid} className="flex items-start gap-2.5 p-2.5">
                        <span
                          className={`mt-0.5 w-7 h-7 shrink-0 rounded-full grid place-items-center border-2 ${
                            translated
                              ? 'bg-[var(--accent)] border-[var(--accent-lip)] text-white'
                              : item.status === 'error'
                                ? 'bg-[rgba(255,75,75,0.16)] border-[var(--red)] text-[#ff9b9b]'
                                : 'bg-[var(--panel2)] border-[var(--line)] text-[var(--muted)]'
                          }`}
                        >
                          {translated ? (
                            <Check size={14} strokeWidth={3.2} />
                          ) : isTranslating ? (
                            <Loader2 size={14} strokeWidth={2.8} className="animate-spin" />
                          ) : (
                            <FileText size={14} strokeWidth={2.4} />
                          )}
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="text-[13px] font-extrabold text-white truncate">
                            {item.file.name}
                          </div>
                          <div className="text-[11px] font-bold text-[var(--muted)] mt-0.5 break-words">
                            {item.pageCount} pages ·{' '}
                            {getLanguageByCode(item.detectedLang)?.name ?? item.detectedLang} ·{' '}
                            {translated
                              ? item.translatedByModel
                                ? 'Model translated'
                                : 'Translated copy added'
                              : 'Original only'}
                          </div>
                          {isTranslating && (() => {
                            const status = formatTranslationStatus(item.progressText, item.progressPct);
                            const displayPct = Math.round(Math.max(0, Math.min(100, item.progressPct ?? 0)));
                            return (
                              <div className="mt-2">
                                <div className="h-2 rounded-full bg-[#2b3e48] overflow-hidden mb-1.5">
                                  <div
                                    className="h-full rounded-full bg-[var(--accent)] sd-progress-stripes transition-[width] duration-300"
                                    style={{
                                      width: `${Math.max(8, Math.min(100, item.progressPct ?? 0))}%`,
                                    }}
                                  />
                                </div>
                                <div className="flex items-center justify-between gap-2 text-[11px] font-bold leading-[1.4]">
                                  <span className="inline-flex items-center gap-1 text-[var(--accent2)] min-w-0 truncate">
                                    <Loader2 size={11} strokeWidth={2.8} className="animate-spin shrink-0" />
                                    <span>{status.label}</span>
                                    <span className="sd-dots" aria-hidden="true">
                                      <span /><span /><span />
                                    </span>
                                    <span className="text-[var(--muted)] truncate">
                                      · {status.pageInfo ? `${status.pageInfo} · ` : ''}{status.detail}
                                    </span>
                                  </span>
                                  <span className="shrink-0 text-[var(--accent2)] tabular-nums">
                                    {displayPct > 0 ? `${displayPct}%` : ''}
                                  </span>
                                </div>
                              </div>
                            );
                          })()}
                          {item.status === 'error' && item.error && (
                            <p className="m-0 mt-1.5 text-[11px] font-bold text-[#ff7777] leading-[1.4] break-words">
                              {item.error}
                            </p>
                          )}
                        </div>
                        <button
                          type="button"
                          aria-label={`Remove ${item.file.name}`}
                          disabled={locked}
                          onClick={() => handleRemoveItem(item.uid)}
                          className="w-7 h-7 shrink-0 rounded-[9px] grid place-items-center text-[var(--muted)] border-2 border-[var(--line)] bg-[var(--panel)] hover:text-white hover:border-[var(--red)] disabled:opacity-40"
                        >
                          <X size={14} strokeWidth={2.8} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          {/* Step 2 */}
          <div className={`relative flex gap-3.5 items-start ${!items.length ? 'opacity-55' : ''}`}>
            <div
              className={`shrink-0 w-9 h-9 rounded-full grid place-items-center border-2 font-black z-[1] ${
                items.some((it) => it.translatedBuffer)
                  ? 'bg-[var(--accent)] border-[var(--accent-lip)] text-white'
                  : items.length
                    ? 'bg-[var(--bg)] border-[var(--accent)] text-white'
                    : 'bg-[var(--bg)] border-[var(--line)] text-[var(--muted)]'
              }`}
            >
              {items.some((it) => it.translatedBuffer) ? (
                <Check size={18} strokeWidth={3.2} />
              ) : (
                '2'
              )}
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 text-[14px] font-extrabold mb-2 flex-wrap">
                <span>Translated copy</span>
                <span className="text-[11px] font-extrabold text-[var(--muted)] bg-[var(--panel2)] border border-[var(--line)] rounded-full px-2 py-0.5">
                  {allModelTranslated ? 'Model translated' : 'Optional'}
                </span>
              </div>
              <input
                ref={transInputRef}
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                onChange={(e) => {
                  const picked = e.target.files?.[0];
                  e.target.value = '';
                  void handlePickTranslated(picked);
                }}
              />
              <button
                type="button"
                disabled={!items.length || locked}
                onClick={() => void handleTranslateAll()}
                className="w-full min-h-[50px] px-4 py-3 rounded-[16px] border-2 font-extrabold flex items-center gap-2.5 justify-center border-solid border-[var(--accent)] bg-[rgba(88,204,2,0.16)] text-white hover:bg-[rgba(88,204,2,0.24)] disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
              >
                {translating ? (
                  <Loader2 size={18} strokeWidth={2.8} className="animate-spin" />
                ) : (
                  <Languages size={18} strokeWidth={2.6} />
                )}
                <span>
                  {translating
                    ? 'Translating with offline model...'
                    : allModelTranslated
                      ? items.length > 1
                        ? 'Re-translate all with offline model'
                        : 'Re-translate with offline model'
                      : items.length > 1
                        ? 'Translate all with offline model'
                        : 'Translate with offline model'}
                </span>
              </button>

              {single && !translating && (
                <>
                  <button
                    type="button"
                    disabled={locked}
                    onClick={() => transInputRef.current?.click()}
                    className={`w-full min-h-[46px] px-4 py-2.5 mt-2.5 rounded-[16px] border-2 font-extrabold flex items-center gap-2.5 transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                      items[0].translatedBuffer
                        ? 'border-[var(--accent)] border-solid bg-[rgba(88,204,2,0.14)] text-white justify-between'
                        : 'border-dashed border-[var(--accent)] bg-[rgba(88,204,2,0.08)] text-[var(--accent2)] justify-center hover:bg-[rgba(88,204,2,0.14)]'
                    }`}
                  >
                    {items[0].translatedBuffer ? (
                      <>
                        <span className="truncate text-[13px]">
                          {items[0].translatedFile?.name}
                        </span>
                        <span className="text-[12px] text-[var(--accent2)] border border-[var(--accent)] rounded-full px-2.5 py-0.5 shrink-0">
                          Change
                        </span>
                      </>
                    ) : (
                      <>
                        <Plus size={17} strokeWidth={3} />
                        <span>Or choose translated PDF manually</span>
                      </>
                    )}
                  </button>
                  <p className="text-[12px] font-bold text-[var(--muted)] mt-1.5 mb-0">
                    Its pages should be in the same order as your file.
                  </p>
                </>
              )}

              {items.length > 1 && !translating && (
                <p className="text-[12px] font-bold text-[var(--muted)] mt-2.5 mb-0 leading-[1.5]">
                  Manual translated-copy matching is available when importing one file. For multiple
                  files, translate all now or translate each lesson later from its card.
                </p>
              )}
            </div>
          </div>
        </div>

        {error && <p className="text-[#ff7777] text-[13px] font-bold mb-3 break-words">{error}</p>}

        <button
          type="button"
          disabled={!items.length || locked}
          onClick={() => void handleImport()}
          className="sd-btn-primary w-full py-3.5 text-[15.5px]"
        >
          {busy
            ? 'Importing...'
            : translating
              ? 'Translating...'
              : items.length > 1
                ? `Import ${items.length} files${failedCount ? ' (with warnings)' : ''}`
                : isFilesMode
                  ? 'Import file'
                  : 'Import lesson'}
        </button>
      </div>
    </div>
  );
}

interface SettingsModalProps {
  profile: UserProfile;
  glossary: string[];
  onClose: () => void;
  onSaveProfile: (profile: UserProfile) => void;
  onSaveGlossary: (terms: string[]) => void;
  onResetWorkspace: () => void;
}

export function SettingsModal({
  profile,
  glossary,
  onClose,
  onSaveProfile,
  onSaveGlossary,
  onResetWorkspace,
}: SettingsModalProps) {
  const [termsText, setTermsText] = useState(glossary.join('\n'));
  const [savedMsg, setSavedMsg] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);

  const handleSaveGlossary = () => {
    const cleaned = termsText
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    onSaveGlossary(cleaned);
    setSavedMsg('Glossary saved.');
    setTimeout(() => setSavedMsg(''), 2000);
  };

  return (
    <div
      className="fixed inset-0 bg-[rgba(8,15,19,0.78)] backdrop-blur-[6px] flex items-center justify-center p-[18px] z-50"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-[var(--panel)] text-white w-full max-w-[500px] max-h-[90vh] overflow-auto p-[26px] border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip),0_28px_80px_rgba(0,0,0,0.65)] rounded-[24px]"
      >
        <div className="flex justify-between items-center mb-[18px]">
          <h2 className="m-0 text-[22px] font-black">Tools</h2>
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="bg-[var(--panel2)] text-[var(--muted)] border-2 border-[var(--line)] rounded-[12px] w-[38px] h-[38px] text-[24px] font-extrabold grid place-items-center hover:text-white hover:border-[var(--accent)]"
          >
            ×
          </button>
        </div>

        {/* Keep words in English */}
        <div className="mb-5">
          <label className="block text-[13.5px] font-extrabold text-[#e2eff5] mb-2">
            Keep these words in English (one per line)
          </label>
          <textarea
            rows={5}
            value={termsText}
            onChange={(e) => setTermsText(e.target.value)}
            className="w-full p-3 rounded-[14px] bg-[var(--bg)] text-white border-2 border-[var(--line)] outline-none focus:border-[var(--accent)]"
          />
          <div className="flex items-center justify-between gap-3 mt-2">
            <button
              type="button"
              onClick={handleSaveGlossary}
              className="sd-btn-primary py-2.5 px-5 text-[14px]"
            >
              Save glossary
            </button>
            {savedMsg && (
              <span className="text-[13px] font-extrabold text-[var(--accent2)]">{savedMsg}</span>
            )}
          </div>
        </div>

        {/* Language Pair */}
        <div className="mb-5 space-y-2.5">
          <label className="block text-[13.5px] font-extrabold text-[#e2eff5]">
            Translation language
          </label>

          <div className="flex items-center gap-3 p-3.5 bg-[var(--bg)] border-2 border-[var(--line)] rounded-[16px]">
            <div className="w-10 h-10 shrink-0 rounded-[12px] grid place-items-center bg-[rgba(88,204,2,0.16)] border-2 border-[var(--accent)] text-[var(--accent2)] text-[16px] font-black">
              A
            </div>
            <div className="flex-1 min-w-0">
              <strong className="block text-[14px] text-white">From</strong>
              <small className="block text-[12px] text-[var(--muted)]">File language</small>
            </div>
            <select
              value={profile.sourceLang}
              onChange={(e) =>
                onSaveProfile({ ...profile, sourceLang: e.target.value as LanguageCode })
              }
              className="w-[155px] px-2.5 py-2 rounded-[12px] bg-[var(--panel)] text-white border-2 border-[var(--line)] font-bold text-[13.5px] outline-none focus:border-[var(--accent)]"
            >
              {SOURCE_LANGUAGE_OPTIONS.map((lang) => (
                <option key={lang.code} value={lang.code} className="bg-[#132128] text-white">
                  {lang.code === 'auto' ? 'Auto-detect' : lang.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-3 p-3.5 bg-[var(--bg)] border-2 border-[var(--line)] rounded-[16px]">
            <div className="w-10 h-10 shrink-0 rounded-[12px] grid place-items-center bg-[rgba(88,204,2,0.16)] border-2 border-[var(--accent)] text-[var(--accent2)] text-[16px] font-black">
              →
            </div>
            <div className="flex-1 min-w-0">
              <strong className="block text-[14px] text-white">To</strong>
              <small className="block text-[12px] text-[var(--muted)]">Translation language</small>
            </div>
            <select
              value={profile.targetLang}
              onChange={(e) =>
                onSaveProfile({ ...profile, targetLang: e.target.value as LanguageCode })
              }
              className="w-[155px] px-2.5 py-2 rounded-[12px] bg-[var(--panel)] text-white border-2 border-[var(--line)] font-bold text-[13.5px] outline-none focus:border-[var(--accent)]"
            >
              {TARGET_LANGUAGE_OPTIONS.map((lang) => (
                <option key={lang.code} value={lang.code} className="bg-[#132128] text-white">
                  {lang.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Reset */}
        <div className="pt-3 border-t-2 border-[var(--line)]">
          {!confirmReset ? (
            <>
              <button
                type="button"
                onClick={() => setConfirmReset(true)}
                className="sd-btn-alt w-full py-2.5 text-[14px] text-[#ff9b9b] hover:!border-[var(--red)] hover:!text-[#ff4b4b] inline-flex items-center justify-center gap-2"
              >
                <RotateCcw size={15} strokeWidth={2.6} />
                <span>Reset all data</span>
              </button>
              <p className="m-0 mt-2 text-[11.5px] font-bold text-[var(--muted)] text-center leading-[1.5]">
                Deletes all courses, lessons, PDFs, images and settings, then returns to the welcome
                screen.
              </p>
            </>
          ) : (
            <>
              <p className="m-0 mb-2.5 text-[12.5px] font-bold text-[#ffb3b3] text-center leading-[1.5]">
                This permanently deletes all courses, lessons, saved PDFs, images and settings.
              </p>
              <div className="flex gap-2.5">
                <button
                  type="button"
                  onClick={() => setConfirmReset(false)}
                  className="sd-btn-alt flex-1 py-2.5 text-[14px]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={onResetWorkspace}
                  className="flex-1 py-2.5 rounded-[14px] bg-[var(--red)] text-white font-black text-[14px] shadow-[0_4px_0_var(--red-lip)]"
                >
                  Confirm reset
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
