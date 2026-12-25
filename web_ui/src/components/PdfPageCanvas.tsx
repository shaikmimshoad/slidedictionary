import { useEffect, useRef, useState } from 'react';
import type { LoadedPdf } from '../utils/pdfTools';

interface PdfPageCanvasProps {
  doc: LoadedPdf;
  pageNumber: number; // 1-indexed
  containerWidth: number;
  containerHeight: number;
  isThumbnail?: boolean;
}

export function PdfPageCanvas({
  doc,
  pageNumber,
  containerWidth,
  containerHeight,
  isThumbnail = false,
}: PdfPageCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let activeTask: { cancel: () => void; promise: Promise<void> } | null = null;

    async function render() {
      // Always keep the visible canvas mounted. If an error message replaced it
      // in the DOM, later resize/page-change effects had no canvas to draw on
      // and the pane stayed stuck on "Could not display page N" forever.
      const visibleCanvas = canvasRef.current;
      if (!visibleCanvas) return;
      if (pageNumber < 1 || pageNumber > doc.numPages) {
        setError('No page here');
        return;
      }

      setError(null);

      // Render into a fresh offscreen canvas each time. PDF.js refuses to run two
      // render() operations on the same canvas at once, which used to surface as
      // "Could not display page N" whenever the pane resized or pages changed.
      const renderCanvas = document.createElement('canvas');

      try {
        const page = await doc.getPage(pageNumber);
        if (cancelled) return;

        const baseViewport = page.getViewport({ scale: 1 });
        let targetScale = 1;

        if (isThumbnail) {
          targetScale = Math.min(190 / baseViewport.width, 106 / baseViewport.height);
        } else {
          const availW = Math.max(120, containerWidth - 24);
          const availH = Math.max(120, containerHeight - 24);
          targetScale = Math.min(availW / baseViewport.width, availH / baseViewport.height, 3.0);
        }

        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const viewport = page.getViewport({ scale: targetScale * dpr });
        const cssWidth = Math.round(viewport.width / dpr);
        const cssHeight = Math.round(viewport.height / dpr);

        renderCanvas.width = Math.round(viewport.width);
        renderCanvas.height = Math.round(viewport.height);

        const renderCtx = renderCanvas.getContext('2d');
        if (!renderCtx) return;
        renderCtx.clearRect(0, 0, renderCanvas.width, renderCanvas.height);

        activeTask = page.render({
          canvasContext: renderCtx,
          viewport,
        });
        await activeTask.promise;
        if (cancelled) return;

        // Re-read the ref right before copying: a page change may have kept the
        // same canvas mounted while an earlier render was cancelled.
        const targetCanvas = canvasRef.current;
        if (!targetCanvas) return;
        targetCanvas.width = renderCanvas.width;
        targetCanvas.height = renderCanvas.height;
        targetCanvas.style.width = `${cssWidth}px`;
        targetCanvas.style.height = `${cssHeight}px`;
        const visibleCtx = targetCanvas.getContext('2d');
        if (!visibleCtx) return;
        visibleCtx.clearRect(0, 0, targetCanvas.width, targetCanvas.height);
        visibleCtx.drawImage(renderCanvas, 0, 0);
      } catch (err) {
        if (!cancelled) {
          const msg = err instanceof Error ? err.message : String(err);
          if (!msg.toLowerCase().includes('cancel')) {
            console.error('PDF page render failed:', pageNumber, err);
            setError(`Could not display page ${pageNumber}`);
          }
        }
      }
    }

    void render();

    return () => {
      cancelled = true;
      try {
        activeTask?.cancel();
      } catch {
        // ignore cancel errors
      }
    };
  }, [doc, pageNumber, containerWidth, containerHeight, isThumbnail, retryTick]);

  return (
    <div className="relative inline-flex items-center justify-center">
      <canvas
        ref={canvasRef}
        className={`${
          error ? 'hidden' : 'block'
        } rounded-[8px] bg-white shadow-[0_10px_30px_rgba(0,0,0,0.45)]`}
      />
      {error && (
        <div className="flex flex-col items-center gap-2.5 px-6 py-10 text-center text-[14px] font-bold text-[var(--muted)]">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => {
              setError(null);
              setRetryTick((n) => n + 1);
            }}
            className="sd-btn-alt px-3.5 py-1.5 text-[12px]"
          >
            Try again
          </button>
        </div>
      )}
    </div>
  );
}
