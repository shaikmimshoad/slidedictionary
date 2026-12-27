import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Download, Loader2, Pencil, Plus, RefreshCw, Trash2, X } from 'lucide-react';
import { getLanguageByCode } from '../data/languages';
import { translatePageOffline } from '../services/desktopBridge';
import type { LanguageCode, Lesson, LessonReaderState } from '../types';
import { loadPdfBlob, pdfStorageKey, savePdfBlob } from '../utils/pdfDb';
import { exportSideBySidePdf } from '../utils/exportSideBySidePdf';
import {
  exportReorderedPdf,
  openPdfDocument,
  rebuildPdfPages,
  spliceTranslatedPagePdf,
  type LoadedPdf,
} from '../utils/pdfTools';
import { computeRetranslatedOrder } from '../utils/order';
import { formatTranslationStatus } from '../utils/translationStatus';
import { getSampleSlidePair, SAMPLE_DECKS } from '../utils/sampleDecks';
import { loadReaderState, saveReaderState } from '../utils/storage';
import { PdfPageCanvas } from './PdfPageCanvas';
import { SampleSlideCanvas } from './SampleSlideCanvas';

interface SplitPdfReaderProps {
  lesson: Lesson;
  activeSourceLang: LanguageCode;
  activeTargetLang: LanguageCode;
  glossary: string[];
  onUpdateLesson: (lesson: Lesson) => void;
  onBack: () => void;
}

type ViewMode = 'both' | 'original' | 'translated';
type PaneKind = 'original' | 'translated';

interface PageManagerPanelProps {
  pane: PaneKind;
  title: string;
  order: number[];
  currentPage: number;
  isSample: boolean;
  doc: LoadedPdf | null;
  deckId?: string;
  effectiveSource: LanguageCode;
  effectiveTarget: LanguageCode;
  isRtl: boolean;
  canExport: boolean;
  onSelectPage: (index: number) => void;
  onReorder: (fromIdx: number, toIdx: number) => void;
  onRequestDeleteMany: (indices: number[]) => void;
  onExport: () => void;
  onClose: () => void;
  side: 'left' | 'right';
}

function PageManagerPanel({
  pane,
  title,
  order,
  currentPage,
  isSample,
  doc,
  deckId,
  effectiveSource,
  effectiveTarget,
  isRtl,
  canExport,
  onSelectPage,
  onReorder,
  onRequestDeleteMany,
  onExport,
  onClose,
  side,
}: PageManagerPanelProps) {
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [deleteMode, setDeleteMode] = useState(false);
  const [selectedIndices, setSelectedIndices] = useState<number[]>([]);

  const deck = isSample
    ? SAMPLE_DECKS[deckId ?? 'memory-hierarchy'] ?? SAMPLE_DECKS['memory-hierarchy']
    : null;

  const validSelected = useMemo(
    () => selectedIndices.filter((i) => i >= 0 && i < order.length),
    [selectedIndices, order.length]
  );

  // Exit delete mode cleanly if only 1 page remains
  useEffect(() => {
    if (order.length <= 1 && deleteMode) {
      setDeleteMode(false);
      setSelectedIndices([]);
    }
  }, [order.length, deleteMode]);

  const toggleSelected = (pos: number) => {
    setSelectedIndices((prev) =>
      prev.includes(pos) ? prev.filter((i) => i !== pos) : [...prev, pos]
    );
  };

  const exitDeleteMode = () => {
    setDeleteMode(false);
    setSelectedIndices([]);
  };

  const wouldDeleteAll = validSelected.length >= order.length;

  return (
    <aside
      className={`w-[232px] shrink-0 bg-[#18262e] border-[var(--line)] p-3 flex flex-col gap-2.5 min-h-0 z-10 ${
        side === 'left' ? 'border-r-2' : 'border-l-2'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="m-0 text-[13.5px] font-extrabold text-white truncate">{title}</h2>
          <p className="m-0 mt-0.5 text-[11.5px] font-semibold text-[var(--muted)] leading-snug">
            {deleteMode
              ? 'Check the pages you want to delete.'
              : 'Drag pages to reorder.'}
          </p>
        </div>
        <button
          type="button"
          aria-label={`Close ${title}`}
          onClick={onClose}
          className="w-7 h-7 shrink-0 rounded-[8px] grid place-items-center bg-[var(--panel2)] border border-[var(--line)] text-[var(--muted)] hover:text-white hover:border-[var(--accent)]"
        >
          <X size={14} strokeWidth={2.6} />
        </button>
      </div>

      {!deleteMode ? (
        <div className="flex flex-col gap-1.5">
          {canExport && (
            <button
              type="button"
              onClick={onExport}
              className="bg-[var(--panel2)] text-[var(--accent2)] border-2 border-[var(--line)] rounded-[10px] py-1.5 px-2.5 text-[12px] font-extrabold hover:border-[var(--accent)] flex items-center justify-center gap-1.5"
            >
              <Download size={13} />
              <span>Export PDF</span>
            </button>
          )}
          {order.length > 1 && (
            <button
              type="button"
              onClick={() => {
                setSelectedIndices([]);
                setDeleteMode(true);
              }}
              className="bg-[var(--panel2)] text-[#ff9b9b] border-2 border-[var(--line)] rounded-[10px] py-1.5 px-2.5 text-[12px] font-extrabold hover:border-[var(--red)] hover:text-[#ff4b4b] flex items-center justify-center gap-1.5"
            >
              <Trash2 size={13} />
              <span>Delete</span>
            </button>
          )}
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={exitDeleteMode}
              className="flex-1 bg-[var(--panel2)] text-white border-2 border-[var(--line)] rounded-[10px] py-1.5 px-2 text-[12px] font-extrabold hover:border-[var(--accent)]"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={validSelected.length === 0 || wouldDeleteAll}
              onClick={() => {
                onRequestDeleteMany(validSelected);
                exitDeleteMode();
              }}
              className="flex-1 rounded-[10px] py-1.5 px-2 text-[12px] font-black bg-[var(--red)] text-white shadow-[0_3px_0_var(--red-lip)] disabled:opacity-40 disabled:shadow-none disabled:cursor-not-allowed"
            >
              Delete{validSelected.length > 0 ? ` (${validSelected.length})` : ''}
            </button>
          </div>
          {wouldDeleteAll && (
            <p className="m-0 text-[11px] font-bold text-[#ff9b9b] text-center">
              Keep at least 1 page.
            </p>
          )}
        </div>
      )}

      <div className="flex-1 overflow-y-auto bg-[var(--bg)] border border-[var(--line)] rounded-[10px] p-1.5 space-y-1.5">
        {order.map((pageIdx, pos) => {
          const selected = pos === currentPage;
          const checked = validSelected.includes(pos);
          const slideForThumb =
            isSample && deck
              ? getSampleSlidePair(deck.id, pageIdx, effectiveSource, effectiveTarget)
              : null;

          return (
            <div
              key={`${pane}-${pageIdx}-${pos}`}
              draggable={!deleteMode}
              onDragStart={() => {
                if (!deleteMode) setDragIndex(pos);
              }}
              onDragOver={(e) => {
                if (!deleteMode) e.preventDefault();
              }}
              onDrop={() => {
                if (!deleteMode && dragIndex !== null) onReorder(dragIndex, pos);
                setDragIndex(null);
              }}
              onClick={() => {
                if (deleteMode) toggleSelected(pos);
                else onSelectPage(pos);
              }}
              className={`p-2 rounded-[8px] cursor-pointer border transition-colors ${
                deleteMode && checked
                  ? 'bg-[#3b1c20] border-[var(--red)] text-white'
                  : selected && !deleteMode
                    ? 'bg-[var(--panel2)] border-[var(--accent)] text-[var(--accent2)]'
                    : 'bg-transparent border-transparent text-[#f4f7f6] hover:bg-[#1b2b34]'
              }`}
            >
              <div className="flex items-center justify-between mb-1.5 min-h-[24px]">
                <span className="text-[12px] font-extrabold">Page {pos + 1}</span>
                {deleteMode && (
                  <input
                    type="checkbox"
                    checked={checked}
                    aria-label={`Select page ${pos + 1}`}
                    onClick={(e) => e.stopPropagation()}
                    onChange={() => toggleSelected(pos)}
                    className="w-4 h-4 accent-[#ff4b4b] cursor-pointer"
                  />
                )}
              </div>
              <div className="w-full h-[96px] rounded-[8px] bg-[#0f1c21] border border-[var(--line)] flex items-center justify-center overflow-hidden p-1">
                {!isSample && doc ? (
                  <PdfPageCanvas
                    doc={doc}
                    pageNumber={pageIdx + 1}
                    containerWidth={172}
                    containerHeight={88}
                    isThumbnail
                  />
                ) : slideForThumb ? (
                  <SampleSlideCanvas
                    slide={
                      pane === 'translated' ? slideForThumb.translated : slideForThumb.original
                    }
                    isRtl={isRtl}
                    compact
                  />
                ) : (
                  <span className="text-[11px] font-bold text-[var(--muted)]">Page {pos + 1}</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </aside>
  );
}

export function SplitPdfReader({
  lesson,
  activeSourceLang,
  activeTargetLang,
  glossary,
  onUpdateLesson,
  onBack,
}: SplitPdfReaderProps) {
  const isSample = lesson.kind === 'sample';
  const deck = isSample
    ? SAMPLE_DECKS[lesson.sampleDeckId ?? 'memory-hierarchy'] ?? SAMPLE_DECKS['memory-hierarchy']
    : null;

  const [readerState, setReaderState] = useState<LessonReaderState>(() =>
    loadReaderState(lesson.id, lesson.pageCount)
  );
  const [viewMode, setViewMode] = useState<ViewMode>(() => {
    const hasT = isSample || Boolean(lesson.hasTranslatedBlob);
    return hasT ? 'both' : 'original';
  });
  const [currentPage, setCurrentPage] = useState<number>(() =>
    Math.max(0, Math.min(readerState.originalPage ?? 0, Math.max(0, lesson.pageCount - 1)))
  );

  // Loaded real PDF documents
  const [origDoc, setOrigDoc] = useState<LoadedPdf | null>(null);
  const [transDoc, setTransDoc] = useState<LoadedPdf | null>(null);
  const [origBuffer, setOrigBuffer] = useState<ArrayBuffer | null>(null);
  const [transBuffer, setTransBuffer] = useState<ArrayBuffer | null>(null);
  const [loadingPdfs, setLoadingPdfs] = useState(!isSample);

  // Separate per-PDF page edit panels (opened by pencil icon at top of each PDF)
  const [origPagesOpen, setOrigPagesOpen] = useState(false);
  const [transPagesOpen, setTransPagesOpen] = useState(false);

  // Confirm delete modal for single or multiple selected pages
  const [pendingDelete, setPendingDelete] = useState<{
    pane: PaneKind;
    indices: number[];
  } | null>(null);

  // Dialogs
  const [noteOpen, setNoteOpen] = useState(false);
  const [noteDraft, setNoteDraft] = useState('');
  const [gotoOpen, setGotoOpen] = useState(false);
  const [gotoValue, setGotoValue] = useState('');
  const [toastMsg, setToastMsg] = useState('');
  const [retranslateJob, setRetranslateJob] = useState<{
    displayPos: number;
    text: string;
    pct: number;
  } | null>(null);
  const [exportingSideBySide, setExportingSideBySide] = useState(false);
  const toastTimerRef = useRef<number | null>(null);

  const showToast = (msg: string) => {
    setToastMsg(msg);
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToastMsg(''), 2600);
  };

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current);
    };
  }, []);

  const attachInputRef = useRef<HTMLInputElement>(null);
  const origPaneRef = useRef<HTMLDivElement>(null);
  const transPaneRef = useRef<HTMLDivElement>(null);
  const [origSize, setOrigSize] = useState({ width: 520, height: 640 });
  const [transSize, setTransSize] = useState({ width: 520, height: 640 });

  // Load real PDF blobs from IndexedDB
  useEffect(() => {
    if (isSample) {
      setLoadingPdfs(false);
      return;
    }
    let cancelled = false;
    let loadedOrig: LoadedPdf | null = null;
    let loadedTrans: LoadedPdf | null = null;

    async function load() {
      setLoadingPdfs(true);
      try {
        const oBuf = await loadPdfBlob(pdfStorageKey(lesson.id, 'original'));
        if (oBuf && !cancelled) {
          setOrigBuffer(oBuf);
          loadedOrig = await openPdfDocument(oBuf);
          if (!cancelled) setOrigDoc(loadedOrig);
        }
        const tBuf = await loadPdfBlob(pdfStorageKey(lesson.id, 'translated'));
        if (tBuf && !cancelled) {
          setTransBuffer(tBuf);
          loadedTrans = await openPdfDocument(tBuf);
          if (!cancelled) {
            setTransDoc(loadedTrans);
            setViewMode('both');
          }
        }
      } finally {
        if (!cancelled) setLoadingPdfs(false);
      }
    }

    void load();

    return () => {
      cancelled = true;
      if (loadedOrig) void loadedOrig.cleanup();
      if (loadedTrans) void loadedTrans.cleanup();
    };
  }, [isSample, lesson.id]);

  // Measure each PDF pane independently for crisp fit
  useEffect(() => {
    const observe = (
      el: HTMLDivElement | null,
      setter: (size: { width: number; height: number }) => void
    ) => {
      if (!el) return undefined;
      const measure = () => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          setter({ width: r.width, height: r.height });
        }
      };
      measure();
      const ro = new ResizeObserver(measure);
      ro.observe(el);
      return () => ro.disconnect();
    };

    const cleanupOrig = observe(origPaneRef.current, setOrigSize);
    const cleanupTrans = observe(transPaneRef.current, setTransSize);
    return () => {
      cleanupOrig?.();
      cleanupTrans?.();
    };
  }, [origPagesOpen, transPagesOpen, viewMode, loadingPdfs]);

  const hasOriginal = isSample || Boolean(origDoc);
  const hasTranslated = isSample || Boolean(transDoc);

  const origOrder = useMemo(() => {
    const len = isSample ? (deck?.englishSlides.length ?? 1) : (origDoc?.numPages ?? lesson.pageCount);
    const valid = readerState.originalOrder.filter((i) => i >= 0 && i < len);
    return valid.length > 0 ? valid : Array.from({ length: Math.max(1, len) }, (_, i) => i);
  }, [isSample, deck, origDoc, lesson.pageCount, readerState.originalOrder]);

  const transOrder = useMemo(() => {
    const len = isSample ? (deck?.englishSlides.length ?? 1) : (transDoc?.numPages ?? lesson.pageCount);
    const valid = readerState.translatedOrder.filter((i) => i >= 0 && i < len);
    return valid.length > 0 ? valid : Array.from({ length: Math.max(1, len) }, (_, i) => i);
  }, [isSample, deck, transDoc, lesson.pageCount, readerState.translatedOrder]);

  const totalPages = Math.max(
    1,
    hasOriginal ? origOrder.length : 0,
    hasTranslated ? transOrder.length : 0
  );
  const safePage = Math.max(0, Math.min(currentPage, totalPages - 1));

  // Persist state on change
  useEffect(() => {
    saveReaderState(lesson.id, {
      ...readerState,
      originalPage: safePage,
      translatedPage: safePage,
      originalOrder: origOrder,
      translatedOrder: transOrder,
    });
  }, [lesson.id, readerState, safePage, origOrder, transOrder]);

  const showOrig = hasOriginal && viewMode !== 'translated';
  const showTrans = hasTranslated && viewMode !== 'original';
  const paneCount = showOrig && showTrans ? 2 : 1;

  const gotoPage = (next: number) => {
    setCurrentPage(Math.max(0, Math.min(next, totalPages - 1)));
  };

  const toggleOriginalPane = () => {
    if (!hasOriginal) return;
    if (!hasTranslated) {
      setViewMode('original');
      return;
    }
    if (viewMode === 'both') {
      setViewMode('translated');
      setOrigPagesOpen(false);
    } else if (viewMode === 'translated') {
      setViewMode('both');
    } else {
      setViewMode('translated');
      setOrigPagesOpen(false);
    }
  };

  const toggleTranslatedPane = () => {
    if (!hasTranslated) return;
    if (!hasOriginal) {
      setViewMode('translated');
      return;
    }
    if (viewMode === 'both') {
      setViewMode('original');
      setTransPagesOpen(false);
    } else if (viewMode === 'original') {
      setViewMode('both');
    } else {
      setViewMode('original');
      setTransPagesOpen(false);
    }
  };

  const cycleView = () => {
    if (!hasOriginal || !hasTranslated) return;
    setViewMode((prev) => {
      const next = prev === 'both' ? 'original' : prev === 'original' ? 'translated' : 'both';
      if (next === 'original') setTransPagesOpen(false);
      if (next === 'translated') setOrigPagesOpen(false);
      return next;
    });
  };

  const handleOpenNote = () => {
    setNoteDraft(readerState.notes[safePage] ?? '');
    setNoteOpen(true);
  };

  const handleSaveNote = () => {
    const trimmed = noteDraft.trim();
    setReaderState((prev) => {
      const nextNotes = { ...prev.notes };
      if (trimmed) nextNotes[safePage] = trimmed;
      else delete nextNotes[safePage];
      return { ...prev, notes: nextNotes };
    });
    setNoteOpen(false);
  };

  const handleAttachTranslated = async (file: File | undefined) => {
    if (!file) return;
    try {
      const buf = await file.arrayBuffer();
      const loaded = await openPdfDocument(buf);
      await savePdfBlob(pdfStorageKey(lesson.id, 'translated'), buf);
      if (transDoc) void transDoc.cleanup();
      setTransBuffer(buf);
      setTransDoc(loaded);
      setViewMode('both');
      setReaderState((prev) => ({
        ...prev,
        translatedOrder: Array.from({ length: loaded.numPages }, (_, i) => i),
      }));
      onUpdateLesson({
        ...lesson,
        hasTranslatedBlob: true,
        translatedFileName: file.name,
        translatedPages: Math.min(loaded.numPages, lesson.pageCount),
      });
    } catch {
      // ignore invalid file
    }
  };

  const handleReorder = (pane: PaneKind, fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx || fromIdx < 0 || toIdx < 0) return;
    setReaderState((prev) => {
      const key = pane === 'translated' ? 'translatedOrder' : 'originalOrder';
      const base = [...(pane === 'translated' ? transOrder : origOrder)];
      const [moved] = base.splice(fromIdx, 1);
      base.splice(toIdx, 0, moved);
      return { ...prev, [key]: base };
    });
  };

  const handleConfirmDeletePages = async () => {
    if (!pendingDelete) return;
    const { pane, indices } = pendingDelete;
    const order = pane === 'translated' ? transOrder : origOrder;
    const removeSet = new Set(indices);
    const nextOrder = order.filter((_, pos) => !removeSet.has(pos));
    if (nextOrder.length === 0) {
      setPendingDelete(null);
      return;
    }

    // Translated deletions are physical: rebuild the translated PDF without
    // these pages so restore/re-translate alignment stays correct.
    if (pane === 'translated' && transBuffer) {
      try {
        const rebuilt = await rebuildPdfPages(transBuffer, nextOrder);
        const loaded = await openPdfDocument(rebuilt.pdfBuffer);
        await savePdfBlob(pdfStorageKey(lesson.id, 'translated'), rebuilt.pdfBuffer);
        if (transDoc) void transDoc.cleanup();
        setTransBuffer(rebuilt.pdfBuffer);
        setTransDoc(loaded);
        setReaderState((prev) => ({
          ...prev,
          translatedOrder: Array.from({ length: rebuilt.newPageCount }, (_, i) => i),
        }));
        onUpdateLesson({
          ...lesson,
          hasTranslatedBlob: true,
          translatedPages: rebuilt.newPageCount,
        });
        if (safePage >= rebuilt.newPageCount) setCurrentPage(rebuilt.newPageCount - 1);
        setPendingDelete(null);
        return;
      } catch {
        // Fall through to the order-only update below.
      }
    }

    setReaderState((prev) => {
      const key = pane === 'translated' ? 'translatedOrder' : 'originalOrder';
      return { ...prev, [key]: nextOrder };
    });
    const nextMax = Math.max(
      1,
      pane === 'original' ? nextOrder.length : origOrder.length,
      pane === 'translated' ? nextOrder.length : transOrder.length
    );
    if (safePage >= nextMax) {
      setCurrentPage(Math.max(0, nextMax - 1));
    }
    setPendingDelete(null);
  };

  const handleRetranslateCurrentPage = async () => {
    if (retranslateJob || safePage >= origOrder.length) return;
    const displayPos = safePage;
    const targetOrigIdx = origOrder[displayPos];
    const plan = computeRetranslatedOrder(transOrder, origOrder, targetOrigIdx);

    if (!origBuffer) {
      showToast(
        plan.action === 'restore'
          ? `Offline model not connected yet — page ${displayPos + 1} will return to slot ${plan.targetPos + 1} and shift later pages back down.`
          : `Offline model not connected yet — the new page will replace translated page ${plan.targetPos + 1}.`
      );
      return;
    }

    // Keep the job in the background. The reader stays fully usable: the user
    // can change pages, switch panes and read while this page is translating.
    setRetranslateJob({
      displayPos,
      text: 'Starting offline translation...',
      pct: 0,
    });
    try {
      const result = await translatePageOffline(
        {
          lessonId: lesson.id,
          originalFileName: lesson.sourceFileName,
          originalBuffer: origBuffer,
          pageIndex: targetOrigIdx,
          displayPosition: displayPos,
          sourceLang: effectiveSource,
          targetLang: effectiveTarget,
          glossary,
          layoutEngine: ((lesson.layoutEngine as 'auto' | 'qt-webengine' | 'pymupdf') || 'auto'),
          minFontPx: lesson.minFontPx ?? 9,
          runStage2: false,
        },
        (progress) => {
          setRetranslateJob((prev) =>
            prev
              ? {
                  ...prev,
                  text: progress.text || prev.text,
                  pct:
                    typeof progress.pct === 'number'
                      ? Math.max(0, Math.min(100, progress.pct))
                      : prev.pct,
                }
              : prev
          );
        }
      );

      if (!result.ok) {
        showToast(
          plan.action === 'restore'
            ? `${result.message} (Page ${displayPos + 1} will return to slot ${plan.targetPos + 1} and shift later pages back down.)`
            : `${result.message} (Will replace translated page ${plan.targetPos + 1}.)`
        );
        return;
      }

      const qaPages = result.qaPages ?? [];
      const qaRecord = result.qa as { minFontPx?: number } | undefined;
      const qaPatch = {
        layoutEngine: result.layoutEngine,
        minFontPx: qaRecord?.minFontPx,
        qaPages,
        qaFlaggedPages: qaPages.filter((p) => p.flagged).map((p) => p.page),
      };

      try {
        if (result.fullTranslatedPdfBuffer) {
          const loaded = await openPdfDocument(result.fullTranslatedPdfBuffer);
          await savePdfBlob(pdfStorageKey(lesson.id, 'translated'), result.fullTranslatedPdfBuffer);
          if (transDoc) void transDoc.cleanup();
          setTransBuffer(result.fullTranslatedPdfBuffer);
          setTransDoc(loaded);
          if (!transDoc) setViewMode('both');
          setReaderState((prev) => ({
            ...prev,
            translatedOrder: plan.nextOrder.filter((idx) => idx >= 0 && idx < loaded.numPages),
          }));
          onUpdateLesson({
            ...lesson,
            ...qaPatch,
            hasTranslatedBlob: true,
            translatedPages: Math.min(loaded.numPages, lesson.pageCount),
          });
          showToast(result.message || `Updated translated page ${plan.targetPos + 1}.`);
        } else if (result.translatedPageBuffer) {
          const spliced = await spliceTranslatedPagePdf(
            transBuffer,
            result.translatedPageBuffer,
            transOrder,
            plan.action === 'replace' ? plan.targetPos : null,
            plan.targetPos
          );
          const loaded = await openPdfDocument(spliced.pdfBuffer);
          await savePdfBlob(pdfStorageKey(lesson.id, 'translated'), spliced.pdfBuffer);
          if (transDoc) void transDoc.cleanup();
          setTransBuffer(spliced.pdfBuffer);
          setTransDoc(loaded);
          if (!transDoc) setViewMode('both');
          setReaderState((prev) => ({
            ...prev,
            translatedOrder: spliced.updatedOrder,
          }));
          onUpdateLesson({
            ...lesson,
            ...qaPatch,
            hasTranslatedBlob: true,
            translatedPages: Math.min(spliced.newPageCount, lesson.pageCount),
          });
          showToast(
            plan.action === 'restore'
              ? `Page ${displayPos + 1} restored to slot ${plan.targetPos + 1}.`
              : `Replaced translated page ${plan.targetPos + 1}.`
          );
        } else {
          showToast(result.message || 'Translation finished.');
        }
      } catch {
        showToast('Could not update the translated PDF.');
      }
    } finally {
      setRetranslateJob(null);
    }
  };

  const handleExportPdf = async (pane: PaneKind) => {
    const isTrans = pane === 'translated';
    const buf = isTrans ? transBuffer : origBuffer;
    const fname = isTrans
      ? lesson.translatedFileName ?? `SLIDE DICTIONARY - ${lesson.sourceFileName}`
      : lesson.sourceFileName;
    if (!buf) return;
    await exportReorderedPdf(buf, isTrans ? transOrder : origOrder, fname);
  };

  const handleExportSideBySide = async () => {
    if (exportingSideBySide) return;
    setExportingSideBySide(true);
    try {
      await exportSideBySidePdf({
        title: lesson.title,
        origBuffer,
        transBuffer,
        origOrder,
        transOrder,
        isSample,
        sampleDeckId: deck?.id,
        sourceLang: effectiveSource,
        targetLang: effectiveTarget,
        sourceIsRtl,
        targetIsRtl,
      });
      showToast('Exported side-by-side PDF.');
    } catch {
      showToast('Could not export side-by-side PDF.');
    } finally {
      setExportingSideBySide(false);
    }
  };

  // Keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'TEXTAREA' || tag === 'INPUT') {
        if (e.key === 'Escape') {
          setNoteOpen(false);
          setGotoOpen(false);
        }
        return;
      }

      if (e.key === 'ArrowLeft' || e.key === 'ArrowUp' || e.key === 'PageUp' || e.key === 'Backspace') {
        e.preventDefault();
        gotoPage(safePage - 1);
      } else if (e.key === 'ArrowRight' || e.key === 'ArrowDown' || e.key === 'PageDown' || e.key === ' ') {
        e.preventDefault();
        gotoPage(safePage + 1);
      } else if (e.key === 'Home') {
        e.preventDefault();
        gotoPage(0);
      } else if (e.key === 'End') {
        e.preventDefault();
        gotoPage(totalPages - 1);
      } else if (e.key.toLowerCase() === 'v') {
        cycleView();
      } else if (e.key.toLowerCase() === 'g') {
        e.preventDefault();
        setGotoValue('');
        setGotoOpen(true);
      } else if (e.key === 'Escape') {
        if (pendingDelete) setPendingDelete(null);
        else if (noteOpen) setNoteOpen(false);
        else if (gotoOpen) setGotoOpen(false);
        else if (origPagesOpen || transPagesOpen) {
          setOrigPagesOpen(false);
          setTransPagesOpen(false);
        } else onBack();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const effectiveSource = activeSourceLang === 'auto' ? lesson.sourceLang : activeSourceLang;
  const effectiveTarget = activeTargetLang || lesson.targetLang;
  const targetIsRtl = Boolean(getLanguageByCode(effectiveTarget).rtl);
  const sourceIsRtl = Boolean(getLanguageByCode(effectiveSource).rtl);

  const origSlideIndex = origOrder[Math.min(safePage, origOrder.length - 1)] ?? 0;
  const transSlideIndex = transOrder[Math.min(safePage, transOrder.length - 1)] ?? 0;
  const origMissingAtPage = safePage >= origOrder.length;
  const transMissingAtPage = safePage >= transOrder.length;

  const samplePair = isSample && deck
    ? getSampleSlidePair(deck.id, origSlideIndex, effectiveSource, effectiveTarget)
    : null;
  const sampleTransPair = isSample && deck
    ? getSampleSlidePair(deck.id, transSlideIndex, effectiveSource, effectiveTarget)
    : null;

  const progressPct = ((safePage + 1) / totalPages) * 100;
  const hasNoteHere = Boolean(readerState.notes[safePage]);

  return (
    <div className="fixed inset-0 bg-[var(--bg)] flex flex-col overflow-hidden select-none">
      {/* Top Bar (Pages button removed; each PDF has its own pencil icon at top) */}
      <header className="h-[58px] shrink-0 bg-[var(--panel)] border-b-2 border-[var(--line)] px-4 flex items-center gap-2 z-20">
        <button
          type="button"
          onClick={onBack}
          title="Esc"
          className="bg-[var(--accent)] text-white border-0 border-b-[3px] border-[var(--accent-lip)] rounded-[14px] px-4 sm:px-5 py-2 text-[13.5px] sm:text-[14px] font-extrabold hover:bg-[var(--accent-hover)] active:border-b active:translate-y-[1px] whitespace-nowrap shrink-0"
        >
          ← Back to course
        </button>

        <button
          type="button"
          onClick={handleOpenNote}
          className={`rounded-[13px] px-3.5 py-[7px] text-[13.5px] font-extrabold border-2 transition-colors whitespace-nowrap shrink-0 ${
            hasNoteHere
              ? 'bg-[rgba(255,200,0,0.16)] text-[var(--gold)] border-[var(--gold-lip)]'
              : 'bg-[var(--panel2)] text-[var(--muted)] border-[var(--line)] hover:border-[var(--accent)] hover:text-white'
          }`}
        >
          📝 Note
        </button>

        <button
          type="button"
          disabled={exportingSideBySide || loadingPdfs || (!hasOriginal && !hasTranslated)}
          onClick={() => void handleExportSideBySide()}
          title="Export side-by-side PDF with Slide Dictionary logo"
          className="rounded-[13px] px-3.5 py-[7px] text-[13px] font-extrabold border-2 inline-flex items-center gap-1.5 bg-[var(--panel2)] text-[var(--accent2)] border-[var(--line)] hover:border-[var(--accent)] hover:text-white transition-colors whitespace-nowrap shrink-0 disabled:opacity-45 disabled:cursor-not-allowed"
        >
          <Download size={14} strokeWidth={2.6} />
          <span>{exportingSideBySide ? 'Exporting...' : 'Export PDF'}</span>
        </button>

        <div className="flex-1 min-w-0 text-center px-3 hidden md:block">
          <span className="text-white text-[14px] font-extrabold truncate block">
            {lesson.title}
          </span>
        </div>

        <div className="ml-auto flex items-center gap-2 shrink-0">
          <button
            type="button"
            disabled={!hasOriginal}
            onClick={toggleOriginalPane}
            className={`rounded-[13px] px-3.5 py-[7px] text-[13px] font-extrabold border-2 transition-colors whitespace-nowrap disabled:bg-[#18262e] disabled:text-[#5b6e78] disabled:border-[#293840] ${
              showOrig
                ? 'bg-[rgba(88,204,2,0.18)] text-[var(--accent2)] border-[var(--accent)]'
                : 'bg-[var(--panel2)] text-[var(--muted)] border-[var(--line)] hover:border-[var(--accent)] hover:text-white'
            }`}
          >
            {showOrig ? 'Hide Original' : 'Show Original'}
          </button>

          <button
            type="button"
            disabled={!hasTranslated}
            onClick={toggleTranslatedPane}
            className={`rounded-[13px] px-3.5 py-[7px] text-[13px] font-extrabold border-2 transition-colors whitespace-nowrap disabled:bg-[#18262e] disabled:text-[#5b6e78] disabled:border-[#293840] ${
              showTrans
                ? 'bg-[rgba(88,204,2,0.18)] text-[var(--accent2)] border-[var(--accent)]'
                : 'bg-[var(--panel2)] text-[var(--muted)] border-[var(--line)] hover:border-[var(--accent)] hover:text-white'
            }`}
          >
            {!hasTranslated
              ? 'Not translated yet'
              : showTrans
                ? 'Hide Translated'
                : 'Show Translated'}
          </button>

          {hasOriginal && hasTranslated && (
            <button
              type="button"
              disabled={viewMode === 'both'}
              onClick={() => setViewMode('both')}
              title="Show Original and Translated side by side (V)"
              className="hidden sm:inline-flex rounded-[13px] px-3.5 py-[7px] text-[13px] font-extrabold border-2 transition-colors whitespace-nowrap bg-[var(--panel2)] text-[var(--muted)] border-[var(--line)] hover:border-[var(--accent)] hover:text-white disabled:bg-[#18262e] disabled:text-[#5b6e78] disabled:border-[#293840]"
            >
              Both (2 PDFs)
            </button>
          )}
        </div>
      </header>

      {/* Main Content Area */}
      <div className="flex-1 flex min-h-0 relative">
        {loadingPdfs ? (
          <div className="flex-1 flex items-center justify-center text-[var(--muted)] font-extrabold text-[15px]">
            Loading PDF...
          </div>
        ) : (
          <div className="flex-1 flex min-w-0 min-h-0 relative">
            {/* Separate side-by-side PDF panes, each with its own top pencil icon + page panel */}
            <div
              className={`flex-1 min-w-0 min-h-0 grid ${
                paneCount === 2 ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1'
              }`}
            >
              {/* Original PDF Section */}
              {showOrig && (
                <section
                  className={`flex min-w-0 min-h-0 relative ${
                    paneCount === 2 ? 'md:border-r-2 border-[var(--line)]' : ''
                  }`}
                >
                  {origPagesOpen && (
                    <PageManagerPanel
                      pane="original"
                      title="Original pages"
                      order={origOrder}
                      currentPage={Math.min(safePage, origOrder.length - 1)}
                      isSample={isSample}
                      doc={origDoc}
                      deckId={deck?.id}
                      effectiveSource={effectiveSource}
                      effectiveTarget={effectiveTarget}
                      isRtl={sourceIsRtl}
                      canExport={!isSample && Boolean(origBuffer)}
                      onSelectPage={gotoPage}
                      onReorder={(from, to) => handleReorder('original', from, to)}
                      onRequestDeleteMany={(indices) =>
                        setPendingDelete({ pane: 'original', indices })
                      }
                      onExport={() => void handleExportPdf('original')}
                      onClose={() => setOrigPagesOpen(false)}
                      side="left"
                    />
                  )}

                  <div className="flex-1 flex flex-col min-w-0 min-h-0 relative">
                    {/* Top side bar of Original PDF with Translate again + Pencil icon */}
                    <div className="h-[42px] shrink-0 px-3 flex items-center justify-between gap-2 bg-[#162329] border-b border-[var(--line)]/60 z-10">
                      <span className="text-[12px] font-extrabold tracking-[0.4px] uppercase text-[var(--muted)] truncate">
                        Original PDF
                      </span>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          disabled={origMissingAtPage || Boolean(retranslateJob)}
                          onClick={() => void handleRetranslateCurrentPage()}
                          title={
                            retranslateJob
                              ? 'Translating in the background — you can keep reading other pages'
                              : 'Translate this page again'
                          }
                          className="h-8 px-2.5 rounded-[10px] inline-flex items-center gap-1.5 border-2 bg-[var(--panel2)] border-[var(--line)] text-[var(--muted)] text-[12px] font-extrabold hover:border-[var(--accent)] hover:text-white transition-colors whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                          {retranslateJob ? (
                            <Loader2 size={13} strokeWidth={2.6} className="animate-spin" />
                          ) : (
                            <RefreshCw size={13} strokeWidth={2.5} />
                          )}
                          <span>
                            {retranslateJob
                              ? `Translating page ${retranslateJob.displayPos + 1}...`
                              : 'Translate this page again'}
                          </span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setOrigPagesOpen((v) => !v)}
                          title="Edit Original PDF pages"
                          aria-label="Edit Original PDF pages"
                          className={`w-8 h-8 rounded-[10px] grid place-items-center border-2 transition-colors ${
                            origPagesOpen
                              ? 'bg-[rgba(88,204,2,0.18)] border-[var(--accent)] text-[var(--accent2)]'
                              : 'bg-[var(--panel2)] border-[var(--line)] text-[var(--muted)] hover:border-[var(--accent)] hover:text-white'
                          }`}
                        >
                          <Pencil size={15} strokeWidth={2.5} />
                        </button>
                      </div>
                    </div>

                    <div
                      ref={origPaneRef}
                      className="flex-1 min-w-0 min-h-0 p-2.5 pb-10 flex items-center justify-center overflow-auto relative"
                    >
                      {origMissingAtPage ? (
                        <div className="text-[var(--muted)] text-[14px] font-bold">
                          No page here
                        </div>
                      ) : isSample && samplePair ? (
                        <div className="w-full max-w-[920px] px-1">
                          <SampleSlideCanvas slide={samplePair.original} isRtl={sourceIsRtl} />
                        </div>
                      ) : origDoc ? (
                        <PdfPageCanvas
                          doc={origDoc}
                          pageNumber={origSlideIndex + 1}
                          containerWidth={origSize.width}
                          containerHeight={Math.max(200, origSize.height - 24)}
                        />
                      ) : (
                        <div className="text-[var(--muted)] text-[14px] font-bold">
                          No original PDF found
                        </div>
                      )}
                    </div>
                  </div>
                </section>
              )}

              {/* Translated PDF Section */}
              {showTrans && (
                <section className="flex min-w-0 min-h-0 relative">
                  <div className="flex-1 flex flex-col min-w-0 min-h-0 relative">
                    {/* Top side bar of Translated PDF with Pencil icon */}
                    <div className="h-[42px] shrink-0 px-3 flex items-center justify-between gap-2 bg-[#162329] border-b border-[var(--line)]/60 z-10">
                      <span className="text-[12px] font-extrabold tracking-[0.4px] uppercase text-[var(--muted)] truncate">
                        Translated PDF
                      </span>
                      <button
                        type="button"
                        onClick={() => setTransPagesOpen((v) => !v)}
                        title="Edit Translated PDF pages"
                        aria-label="Edit Translated PDF pages"
                        className={`w-8 h-8 rounded-[10px] grid place-items-center border-2 transition-colors ${
                          transPagesOpen
                            ? 'bg-[rgba(88,204,2,0.18)] border-[var(--accent)] text-[var(--accent2)]'
                            : 'bg-[var(--panel2)] border-[var(--line)] text-[var(--muted)] hover:border-[var(--accent)] hover:text-white'
                        }`}
                      >
                        <Pencil size={15} strokeWidth={2.5} />
                      </button>
                    </div>

                    <div
                      ref={transPaneRef}
                      className="flex-1 min-w-0 min-h-0 p-2.5 pb-10 flex items-center justify-center overflow-auto relative"
                    >
                      {transMissingAtPage ? (
                        <div className="text-[var(--muted)] text-[14px] font-bold">
                          No page here
                        </div>
                      ) : isSample && sampleTransPair ? (
                        <div className="w-full max-w-[920px] px-1">
                          <SampleSlideCanvas
                            slide={sampleTransPair.translated}
                            isRtl={targetIsRtl}
                          />
                        </div>
                      ) : transDoc ? (
                        <PdfPageCanvas
                          doc={transDoc}
                          pageNumber={transSlideIndex + 1}
                          containerWidth={transSize.width}
                          containerHeight={Math.max(200, transSize.height - 24)}
                        />
                      ) : (
                        <div className="text-[var(--muted)] text-[14px] font-bold">
                          Not translated yet
                        </div>
                      )}
                    </div>
                  </div>

                  {transPagesOpen && (
                    <PageManagerPanel
                      pane="translated"
                      title="Translated pages"
                      order={transOrder}
                      currentPage={Math.min(safePage, transOrder.length - 1)}
                      isSample={isSample}
                      doc={transDoc}
                      deckId={deck?.id}
                      effectiveSource={effectiveSource}
                      effectiveTarget={effectiveTarget}
                      isRtl={targetIsRtl}
                      canExport={!isSample && Boolean(transBuffer)}
                      onSelectPage={gotoPage}
                      onReorder={(from, to) => handleReorder('translated', from, to)}
                      onRequestDeleteMany={(indices) =>
                        setPendingDelete({ pane: 'translated', indices })
                      }
                      onExport={() => void handleExportPdf('translated')}
                      onClose={() => setTransPagesOpen(false)}
                      side="right"
                    />
                  )}
                </section>
              )}
            </div>

            {/* Hidden file input to attach translated PDF if original-only */}
            {!isSample && !hasTranslated && showOrig && (
              <input
                ref={attachInputRef}
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                onChange={(e) => {
                  void handleAttachTranslated(e.target.files?.[0]);
                  e.target.value = '';
                }}
              />
            )}

            {/* Bottom floating page counter + subtle prev/next */}
            <div className="absolute bottom-2.5 left-1/2 -translate-x-1/2 flex items-center gap-2 z-20 bg-[#131f24]/85 px-2 py-0.5 rounded-[10px]">
              {!isSample && !hasTranslated && (
                <button
                  type="button"
                  onClick={() => attachInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-[10px] bg-[var(--panel)] border border-[var(--line)] text-[12px] font-extrabold text-[var(--accent2)] hover:border-[var(--accent)]"
                >
                  <Plus size={13} strokeWidth={3} />
                  <span>Add translated PDF</span>
                </button>
              )}

              <button
                type="button"
                disabled={safePage <= 0}
                aria-label="Previous page"
                onClick={() => gotoPage(safePage - 1)}
                className="w-7 h-7 rounded-[8px] grid place-items-center text-[var(--muted)] hover:text-white hover:bg-[var(--panel)] disabled:opacity-30"
              >
                <ChevronLeft size={16} strokeWidth={2.8} />
              </button>

              <button
                type="button"
                onClick={() => {
                  setGotoValue('');
                  setGotoOpen(true);
                }}
                title="Click or press G to jump to a page"
                className="px-2.5 py-0.5 rounded-[8px] text-[13px] font-extrabold text-[var(--muted)] tabular-nums hover:text-white hover:bg-[var(--panel)]"
              >
                {safePage + 1} / {totalPages}
              </button>

              <button
                type="button"
                disabled={safePage >= totalPages - 1}
                aria-label="Next page"
                onClick={() => gotoPage(safePage + 1)}
                className="w-7 h-7 rounded-[8px] grid place-items-center text-[var(--muted)] hover:text-white hover:bg-[var(--panel)] disabled:opacity-30"
              >
                <ChevronRight size={16} strokeWidth={2.8} />
              </button>
            </div>

            {/* Non-blocking page translation status */}
            {retranslateJob && (() => {
              const status = formatTranslationStatus(retranslateJob.text, retranslateJob.pct);
              const displayPct = Math.round(Math.max(0, Math.min(100, retranslateJob.pct)));
              return (
                <div className="absolute bottom-14 left-1/2 -translate-x-1/2 z-30 w-[min(440px,calc(100vw-36px))] bg-[var(--panel)] border-2 border-[var(--accent)] shadow-[0_4px_0_var(--accent-lip),0_12px_32px_rgba(0,0,0,0.45)] rounded-[15px] px-3.5 py-2.5">
                  <div className="flex items-center gap-2 text-[12.5px] font-extrabold text-white">
                    <Loader2 size={14} strokeWidth={2.8} className="animate-spin text-[var(--accent2)] shrink-0" />
                    <span className="inline-flex items-center truncate">
                      Translating page {retranslateJob.displayPos + 1}
                      <span className="sd-dots" aria-hidden="true">
                        <span /><span /><span />
                      </span>
                    </span>
                    <span className="ml-auto shrink-0 text-[var(--accent2)] tabular-nums">
                      {displayPct > 0 ? `${displayPct}%` : ''}
                    </span>
                  </div>
                  <div className="h-2 mt-2 rounded-full bg-[#2b3e48] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[var(--accent)] sd-progress-stripes transition-[width] duration-300"
                      style={{ width: `${Math.max(8, Math.min(100, retranslateJob.pct))}%` }}
                    />
                  </div>
                  <p className="m-0 mt-1.5 text-[11px] font-bold text-[var(--muted)] truncate">
                    {status.detail} · You can keep reading other pages
                  </p>
                </div>
              );
            })()}

            {/* Goto input popover */}
            {gotoOpen && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const parsed = parseInt(gotoValue.trim(), 10);
                  if (!Number.isNaN(parsed)) gotoPage(parsed - 1);
                  setGotoOpen(false);
                }}
                className="absolute bottom-12 left-1/2 -translate-x-1/2 z-30"
              >
                <input
                  type="number"
                  min={1}
                  max={totalPages}
                  autoFocus
                  placeholder="Page"
                  value={gotoValue}
                  onChange={(e) => setGotoValue(e.target.value)}
                  onBlur={() => setGotoOpen(false)}
                  className="w-[92px] px-2 py-1 text-center rounded-[10px] bg-[var(--panel)] text-white border-2 border-[var(--accent)] text-[14px] font-bold outline-none"
                />
              </form>
            )}
          </div>
        )}
      </div>

      {/* 2px green progress line along the very bottom edge */}
      <div className="h-[2px] w-full bg-transparent shrink-0 relative">
        <div
          className="h-full bg-[var(--accent)] transition-[width] duration-200"
          style={{ width: `${Math.max(0, Math.min(100, progressPct))}%` }}
        />
      </div>

      {/* Delete Pages Confirmation Modal */}
      {pendingDelete && (
        <div
          className="fixed inset-0 bg-[rgba(8,15,19,0.78)] backdrop-blur-[6px] flex items-center justify-center p-[18px] z-50"
          onClick={() => setPendingDelete(null)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-[var(--panel)] text-white w-full max-w-[440px] p-[26px] border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip),0_28px_80px_rgba(0,0,0,0.65)] rounded-[24px]"
          >
            <div className="flex justify-between items-center mb-4">
              <h2 className="m-0 text-[22px] font-black">
                {pendingDelete.indices.length === 1 ? 'Delete page?' : 'Delete pages?'}
              </h2>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setPendingDelete(null)}
                className="bg-[var(--panel2)] text-[var(--muted)] border-2 border-[var(--line)] rounded-[12px] w-[38px] h-[38px] text-[22px] font-extrabold grid place-items-center hover:text-white hover:border-[var(--accent)]"
              >
                ×
              </button>
            </div>
            <p className="leading-[1.6] text-[var(--muted)] mb-5 font-bold">
              Are you sure you want to delete{' '}
              <strong className="text-white">
                {pendingDelete.indices.length === 1
                  ? `Page ${pendingDelete.indices[0] + 1}`
                  : `${pendingDelete.indices.length} pages (${pendingDelete.indices
                      .slice()
                      .sort((a, b) => a - b)
                      .map((i) => i + 1)
                      .join(', ')})`}
              </strong>{' '}
              from the{' '}
              <strong className="text-white">
                {pendingDelete.pane === 'translated' ? 'Translated PDF' : 'Original PDF'}
              </strong>
              ?
            </p>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setPendingDelete(null)}
                className="sd-btn-alt flex-1 py-3 px-4 rounded-[14px] text-[15px]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDeletePages}
                className="flex-1 py-3 px-4 rounded-[14px] bg-[var(--red)] text-white font-black text-[15px] shadow-[0_4px_0_var(--red-lip)] active:translate-y-[3px] active:shadow-[0_1px_0_var(--red-lip)]"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Simple Note Modal */}
      {noteOpen && (
        <div
          className="fixed inset-0 bg-[rgba(8,15,19,0.72)] backdrop-blur-[4px] flex items-center justify-center p-4 z-50"
          onClick={() => setNoteOpen(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[440px] bg-[var(--panel)] border-2 border-[var(--line)] shadow-[0_8px_0_var(--lip)] rounded-[22px] p-6"
          >
            <h2 className="m-0 mb-1.5 text-[20px] font-black text-white">Page note</h2>
            <p className="m-0 mb-3 text-[13px] font-bold text-[var(--muted)]">
              Important note for page {safePage + 1}:
            </p>
            <textarea
              rows={5}
              autoFocus
              value={noteDraft}
              onChange={(e) => setNoteDraft(e.target.value)}
              placeholder="Write a note for this page..."
              className="w-full p-3 rounded-[14px] bg-[var(--bg)] text-white border-2 border-[var(--line)] outline-none focus:border-[var(--accent)] font-semibold"
            />
            <div className="flex items-center gap-2.5 mt-4">
              <button
                type="button"
                onClick={() => setNoteOpen(false)}
                className="sd-btn-alt flex-1 py-2.5 text-[14px]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSaveNote}
                className="sd-btn-primary flex-1 py-2.5 text-[14px]"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Lightweight toast notice */}
      {toastMsg && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-12 left-1/2 -translate-x-1/2 max-w-[calc(100vw-32px)] text-center bg-[var(--panel)] text-white border-2 border-[var(--accent)] shadow-[0_4px_0_var(--accent-lip),0_12px_32px_rgba(0,0,0,0.45)] px-4 py-2.5 rounded-[14px] text-[13.5px] font-extrabold z-50"
        >
          {toastMsg}
        </div>
      )}
    </div>
  );
}
