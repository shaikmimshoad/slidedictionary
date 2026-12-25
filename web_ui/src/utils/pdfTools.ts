import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { PDFDocument } from 'pdf-lib';
import { detectLanguageFromText } from '../data/languages';
import type { LanguageCode } from '../types';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

export type LoadedPdf = pdfjsLib.PDFDocumentProxy;

export async function openPdfDocument(data: ArrayBuffer): Promise<LoadedPdf> {
  // Always clone because pdf.js transfers/detaches the underlying buffer
  const copy = new Uint8Array(data.slice(0));
  const loadingTask = pdfjsLib.getDocument({ data: copy });
  return loadingTask.promise;
}

export async function getPdfPageCount(data: ArrayBuffer): Promise<number> {
  const doc = await openPdfDocument(data);
  const count = doc.numPages;
  try {
    await doc.destroy();
  } catch {
    // ignore cleanup errors
  }
  return count;
}

export async function extractPageText(doc: LoadedPdf, pageNumber: number): Promise<string> {
  try {
    const page = await doc.getPage(pageNumber);
    const content = await page.getTextContent();
    return content.items
      .map((item) => ('str' in item ? item.str : ''))
      .join(' ')
      .replace(/\s+/g, ' ')
      .trim();
  } catch {
    return '';
  }
}

export async function extractAllPagesText(doc: LoadedPdf): Promise<string[]> {
  const texts: string[] = [];
  for (let i = 1; i <= doc.numPages; i += 1) {
    texts.push(await extractPageText(doc, i));
  }
  return texts;
}

export async function detectPdfLanguage(data: ArrayBuffer): Promise<{
  language: LanguageCode;
  pageCount: number;
  sampleSnippet: string;
}> {
  const copy = new Uint8Array(data.slice(0));
  const loadingTask = pdfjsLib.getDocument({ data: copy });
  const doc = await loadingTask.promise;
  try {
    const pagesToInspect = Math.min(doc.numPages, 3);
    let combined = '';
    for (let i = 1; i <= pagesToInspect; i += 1) {
      const txt = await extractPageText(doc, i);
      combined += ` ${txt}`;
      if (combined.length > 1500) break;
    }
    const language = detectLanguageFromText(combined);
    return {
      language,
      pageCount: doc.numPages,
      sampleSnippet: combined.trim().slice(0, 140),
    };
  } finally {
    await loadingTask.destroy();
  }
}

export async function exportReorderedPdf(
  sourceData: ArrayBuffer,
  pageOrder: number[],
  fileName: string
): Promise<void> {
  const srcDoc = await PDFDocument.load(sourceData.slice(0));
  const outDoc = await PDFDocument.create();
  const validIndices = pageOrder.filter((i) => i >= 0 && i < srcDoc.getPageCount());
  const copiedPages = await outDoc.copyPages(srcDoc, validIndices);
  copiedPages.forEach((page) => outDoc.addPage(page));
  const pdfBytes = await outDoc.save();
  const blob = new Blob([pdfBytes as unknown as BlobPart], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = fileName.endsWith('.pdf') ? fileName : `${fileName}.pdf`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Physically removes the given 0-based page indices from a PDF, keeping the
 * remaining pages in their existing relative order.
 */
export async function removePagesFromPdfPdf(
  pdfBuffer: ArrayBuffer | null,
  pageIndices: number[]
): Promise<{ pdfBuffer: ArrayBuffer | null; newPageCount: number }> {
  if (!pdfBuffer) return { pdfBuffer: null, newPageCount: 0 };
  const srcDoc = await PDFDocument.load(pdfBuffer.slice(0));
  const count = srcDoc.getPageCount();
  const toRemove = new Set(pageIndices.filter((i) => i >= 0 && i < count));
  const keep = Array.from({ length: count }, (_, i) => i).filter((i) => !toRemove.has(i));
  if (keep.length === count) return { pdfBuffer, newPageCount: count };
  const outDoc = await PDFDocument.create();
  const pages = await outDoc.copyPages(srcDoc, keep);
  pages.forEach((page) => outDoc.addPage(page));
  const bytes = await outDoc.save();
  return { pdfBuffer: bytes.slice().buffer as ArrayBuffer, newPageCount: keep.length };
}

/**
 * Rebuilds a PDF so its pages appear in the supplied order (a permutation of
 * the source physical indices). The returned PDF is already in that order, so
 * callers can use identity page indices for it.
 */
export async function rebuildPdfPages(
  pdfBuffer: ArrayBuffer,
  pageOrder: number[]
): Promise<{ pdfBuffer: ArrayBuffer; newPageCount: number }> {
  const srcDoc = await PDFDocument.load(pdfBuffer.slice(0));
  const count = srcDoc.getPageCount();
  const valid = pageOrder.filter((i) => i >= 0 && i < count);
  const outDoc = await PDFDocument.create();
  const pages = await outDoc.copyPages(srcDoc, valid);
  pages.forEach((page) => outDoc.addPage(page));
  const bytes = await outDoc.save();
  return { pdfBuffer: bytes.slice().buffer as ArrayBuffer, newPageCount: valid.length };
}

/**
 * Replaces an existing translated page OR inserts a restored page into
 * `baseTranslatedBuffer` at `insertAtPos`, preserving exact page alignment.
 */
export async function spliceTranslatedPagePdf(
  baseTranslatedBuffer: ArrayBuffer | null,
  newSinglePageBuffer: ArrayBuffer,
  currentOrder: number[],
  replaceAtPos: number | null,
  insertAtPos: number
): Promise<{ pdfBuffer: ArrayBuffer; newPageCount: number; updatedOrder: number[] }> {
  const outDoc = await PDFDocument.create();
  const singleSrc = await PDFDocument.load(newSinglePageBuffer.slice(0));
  const [newPage] = await outDoc.copyPages(singleSrc, [0]);

  if (!baseTranslatedBuffer) {
    outDoc.addPage(newPage);
    const bytes = await outDoc.save();
    return {
      pdfBuffer: bytes.slice().buffer as ArrayBuffer,
      newPageCount: 1,
      updatedOrder: [0],
    };
  }

  const baseSrc = await PDFDocument.load(baseTranslatedBuffer.slice(0));
  const baseCount = baseSrc.getPageCount();
  const safeOrder = currentOrder.filter((i) => i >= 0 && i < baseCount);
  const workingOrder = safeOrder.length > 0 ? safeOrder : Array.from({ length: baseCount }, (_, i) => i);

  const copiedBase = await outDoc.copyPages(baseSrc, workingOrder);
  const finalPages = [...copiedBase];

  if (replaceAtPos !== null && replaceAtPos >= 0 && replaceAtPos < finalPages.length) {
    finalPages[replaceAtPos] = newPage;
  } else {
    const safeInsert = Math.max(0, Math.min(insertAtPos, finalPages.length));
    finalPages.splice(safeInsert, 0, newPage);
  }

  for (const p of finalPages) {
    outDoc.addPage(p);
  }

  const bytes = await outDoc.save();
  return {
    pdfBuffer: bytes.slice().buffer as ArrayBuffer,
    newPageCount: finalPages.length,
    updatedOrder: Array.from({ length: finalPages.length }, (_, i) => i),
  };
}
