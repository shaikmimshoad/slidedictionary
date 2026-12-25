import { PDFDocument, rgb, StandardFonts } from 'pdf-lib';
import type { DemoSlideContent, LanguageCode } from '../types';
import { getSampleSlidePair } from './sampleDecks';

interface ExportSideBySideOptions {
  title: string;
  origBuffer: ArrayBuffer | null;
  transBuffer: ArrayBuffer | null;
  origOrder: number[];
  transOrder: number[];
  isSample: boolean;
  sampleDeckId?: string;
  sourceLang: LanguageCode;
  targetLang: LanguageCode;
  sourceIsRtl?: boolean;
  targetIsRtl?: boolean;
  onProgress?: (current: number, total: number) => void;
}

function wrapCanvasText(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number
): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let line = '';
  for (const word of words) {
    const test = line ? `${line} ${word}` : word;
    if (ctx.measureText(test).width > maxWidth && line) {
      lines.push(line);
      line = word;
    } else {
      line = test;
    }
  }
  if (line) lines.push(line);
  return lines;
}

function renderSampleSlideToPngBytes(
  slide: DemoSlideContent,
  isRtl: boolean
): Promise<Uint8Array> {
  const width = 960;
  const height = 600;
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return Promise.reject(new Error('Canvas context unavailable'));

  ctx.direction = isRtl ? 'rtl' : 'ltr';
  const align: CanvasTextAlign = isRtl ? 'right' : 'left';
  const xStart = isRtl ? width - 56 : 56;
  const maxW = width - 112;

  // Slide card background
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);

  // Subtle inner border
  ctx.strokeStyle = '#d6dee2';
  ctx.lineWidth = 4;
  ctx.strokeRect(2, 2, width - 4, height - 4);

  // Kicker
  ctx.fillStyle = '#4b606b';
  ctx.font = '700 18px "Nunito", "Segoe UI", system-ui, sans-serif';
  ctx.textAlign = align;
  ctx.fillText(slide.kicker, xStart, 56, maxW);

  // Title
  let y = 122;
  ctx.fillStyle = '#131f24';
  ctx.font = '900 38px "Nunito", "Segoe UI", system-ui, sans-serif';
  const titleLines = wrapCanvasText(ctx, slide.title, maxW);
  for (const tl of titleLines) {
    ctx.fillText(tl, xStart, y, maxW);
    y += 48;
  }

  // Subtitle
  if (slide.subtitle) {
    y += 8;
    ctx.fillStyle = '#4b606b';
    ctx.font = '600 22px "Nunito", "Segoe UI", system-ui, sans-serif';
    for (const sl of wrapCanvasText(ctx, slide.subtitle, maxW)) {
      ctx.fillText(sl, xStart, y, maxW);
      y += 32;
    }
  }

  // Formula box
  if (slide.formula) {
    y += 16;
    ctx.fillStyle = '#f4f7f8';
    ctx.strokeStyle = '#cbd5db';
    ctx.lineWidth = 2;
    ctx.fillRect(56, y - 28, maxW, 54);
    ctx.strokeRect(56, y - 28, maxW, 54);
    ctx.fillStyle = '#131f24';
    ctx.font = '700 22px ui-monospace, SFMono-Regular, monospace';
    ctx.textAlign = 'left';
    ctx.fillText(slide.formula, 74, y + 6, maxW - 36);
    ctx.textAlign = align;
    y += 48;
  }

  // Bullets
  if (slide.bullets && slide.bullets.length > 0) {
    y += 18;
    ctx.font = '600 21px "Nunito", "Segoe UI", system-ui, sans-serif';
    for (const bullet of slide.bullets) {
      const bLines = wrapCanvasText(ctx, bullet, maxW - 28);
      // Green dot
      ctx.fillStyle = '#58cc02';
      ctx.beginPath();
      const dotX = isRtl ? width - 62 : 62;
      ctx.arc(dotX, y - 7, 5, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = '#23343d';
      for (const bl of bLines) {
        const textX = isRtl ? width - 80 : 80;
        ctx.fillText(bl, textX, y, maxW - 28);
        y += 30;
      }
      y += 8;
      if (y > height - 92) break;
    }
  }

  // Callout
  if (slide.callout && y < height - 98) {
    y += 8;
    ctx.fillStyle = '#e8f8d8';
    ctx.strokeStyle = '#58cc02';
    ctx.lineWidth = 2;
    ctx.fillRect(56, y - 22, maxW, 52);
    ctx.strokeRect(56, y - 22, maxW, 52);
    ctx.fillStyle = '#2e6b00';
    ctx.font = '800 18px "Nunito", "Segoe UI", system-ui, sans-serif';
    const cLines = wrapCanvasText(ctx, slide.callout, maxW - 32);
    ctx.fillText(cLines[0] ?? slide.callout, isRtl ? width - 72 : 72, y + 10, maxW - 32);
  }

  // Slide footer line
  ctx.strokeStyle = '#e2e8ec';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(56, height - 56);
  ctx.lineTo(width - 56, height - 56);
  ctx.stroke();

  ctx.fillStyle = '#617682';
  ctx.font = '700 16px "Nunito", "Segoe UI", system-ui, sans-serif';
  ctx.fillText(slide.footerNote ?? 'Slide Dictionary', xStart, height - 28, maxW);

  return new Promise<Uint8Array>((resolve, reject) => {
    canvas.toBlob(async (blob) => {
      if (!blob) return reject(new Error('Could not convert slide to image'));
      const buf = await blob.arrayBuffer();
      resolve(new Uint8Array(buf));
    }, 'image/png');
  });
}

function drawFittedImageOrPage(
  page: ReturnType<PDFDocument['addPage']>,
  item: { width: number; height: number },
  drawFn: (x: number, y: number, w: number, h: number) => void,
  boxX: number,
  boxY: number,
  boxW: number,
  boxH: number
) {
  const scale = Math.min(boxW / Math.max(1, item.width), boxH / Math.max(1, item.height));
  const w = item.width * scale;
  const h = item.height * scale;
  const x = boxX + (boxW - w) / 2;
  const y = boxY + (boxH - h) / 2;

  // Crisp subtle white backdrop behind each page
  page.drawRectangle({
    x: x - 1,
    y: y - 1,
    width: w + 2,
    height: h + 2,
    color: rgb(1, 1, 1),
    borderColor: rgb(0.22, 0.27, 0.31),
    borderWidth: 1,
  });

  drawFn(x, y, w, h);
}

/**
 * Generates a scrollable landscape PDF where every sheet displays
 * Original PDF (left) and Translated PDF (right) side by side,
 * branded with the Slide Dictionary logo and "Made by Slide Dictionary".
 */
export async function exportSideBySidePdf(options: ExportSideBySideOptions): Promise<void> {
  const {
    title,
    origBuffer,
    transBuffer,
    origOrder,
    transOrder,
    isSample,
    sampleDeckId,
    sourceLang,
    targetLang,
    sourceIsRtl = false,
    targetIsRtl = false,
    onProgress,
  } = options;

  const outDoc = await PDFDocument.create();
  outDoc.setTitle(`${title} — Slide Dictionary`);
  outDoc.setCreator('Slide Dictionary');
  outDoc.setProducer('Slide Dictionary');

  const fontBold = await outDoc.embedFont(StandardFonts.HelveticaBold);
  const fontRegular = await outDoc.embedFont(StandardFonts.Helvetica);

  // Load Slide Dictionary logo PNG
  let logoImg: Awaited<ReturnType<typeof outDoc.embedPng>> | null = null;
  try {
    const res = await fetch('./assets/aistudio/logo256_f2317dc6.png');
    if (res.ok) {
      const logoBytes = new Uint8Array(await res.arrayBuffer());
      logoImg = await outDoc.embedPng(logoBytes);
    }
  } catch {
    logoImg = null;
  }

  // Load source PDFs once if exporting real PDF files
  const origSrcDoc = !isSample && origBuffer ? await PDFDocument.load(origBuffer.slice(0)) : null;
  const transSrcDoc =
    !isSample && transBuffer ? await PDFDocument.load(transBuffer.slice(0)) : null;

  const totalPages = Math.max(
    1,
    isSample ? origOrder.length : origSrcDoc ? origOrder.length : 0,
    isSample ? transOrder.length : transSrcDoc ? transOrder.length : 0
  );

  // Wide landscape sheet (points) suitable for side-by-side scrolling
  const SHEET_W = 1280;
  const SHEET_H = 580;
  const MARGIN_X = 28;
  const TOP_BAR_H = 38;
  const FOOTER_H = 44;
  const GAP = 24;

  const PANE_W = (SHEET_W - MARGIN_X * 2 - GAP) / 2;
  const PANE_H = SHEET_H - TOP_BAR_H - FOOTER_H - 16;
  const PANE_Y = FOOTER_H + 8;
  const LEFT_X = MARGIN_X;
  const RIGHT_X = MARGIN_X + PANE_W + GAP;

  const bgColor = rgb(0.075, 0.122, 0.141); // #131f24 Owl Charcoal
  const panelColor = rgb(0.106, 0.169, 0.204); // #1b2b34
  const lineColor = rgb(0.216, 0.275, 0.310); // #37464f
  const greenColor = rgb(0.345, 0.800, 0.008); // #58cc02
  const mutedColor = rgb(0.686, 0.745, 0.776); // #afbec6
  const whiteColor = rgb(1, 1, 1);

  for (let i = 0; i < totalPages; i += 1) {
    onProgress?.(i + 1, totalPages);

    const page = outDoc.addPage([SHEET_W, SHEET_H]);

    // Dark Slide Dictionary canvas background
    page.drawRectangle({ x: 0, y: 0, width: SHEET_W, height: SHEET_H, color: bgColor });

    // Top bar
    page.drawRectangle({
      x: 0,
      y: SHEET_H - TOP_BAR_H,
      width: SHEET_W,
      height: TOP_BAR_H,
      color: panelColor,
    });
    page.drawLine({
      start: { x: 0, y: SHEET_H - TOP_BAR_H },
      end: { x: SHEET_W, y: SHEET_H - TOP_BAR_H },
      thickness: 1.5,
      color: lineColor,
    });

    page.drawText('ORIGINAL PDF', {
      x: LEFT_X,
      y: SHEET_H - TOP_BAR_H + 13,
      size: 11,
      font: fontBold,
      color: mutedColor,
    });
    page.drawText('TRANSLATED PDF', {
      x: RIGHT_X,
      y: SHEET_H - TOP_BAR_H + 13,
      size: 11,
      font: fontBold,
      color: mutedColor,
    });

    // Center divider between left & right
    page.drawLine({
      start: { x: SHEET_W / 2, y: PANE_Y },
      end: { x: SHEET_W / 2, y: PANE_Y + PANE_H },
      thickness: 1.5,
      color: lineColor,
    });

    // Left: Original page
    const origIdx = i < origOrder.length ? origOrder[i] : null;
    if (origIdx !== null) {
      if (isSample) {
        const pair = getSampleSlidePair(
          sampleDeckId ?? 'memory-hierarchy',
          origIdx,
          sourceLang,
          targetLang
        );
        const pngBytes = await renderSampleSlideToPngBytes(pair.original, sourceIsRtl);
        const png = await outDoc.embedPng(pngBytes);
        drawFittedImageOrPage(
          page,
          png,
          (x, y, w, h) => page.drawImage(png, { x, y, width: w, height: h }),
          LEFT_X,
          PANE_Y,
          PANE_W,
          PANE_H
        );
      } else if (origSrcDoc && origIdx >= 0 && origIdx < origSrcDoc.getPageCount()) {
        const [embedded] = await outDoc.embedPages([origSrcDoc.getPages()[origIdx]]);
        drawFittedImageOrPage(
          page,
          embedded,
          (x, y, w, h) => page.drawPage(embedded, { x, y, width: w, height: h }),
          LEFT_X,
          PANE_Y,
          PANE_W,
          PANE_H
        );
      }
    } else {
      page.drawRectangle({
        x: LEFT_X,
        y: PANE_Y,
        width: PANE_W,
        height: PANE_H,
        color: panelColor,
        borderColor: lineColor,
        borderWidth: 1,
      });
      page.drawText('No page here', {
        x: LEFT_X + PANE_W / 2 - 42,
        y: PANE_Y + PANE_H / 2 - 5,
        size: 13,
        font: fontBold,
        color: mutedColor,
      });
    }

    // Right: Translated page
    const transIdx = i < transOrder.length ? transOrder[i] : null;
    if (transIdx !== null) {
      if (isSample) {
        const pair = getSampleSlidePair(
          sampleDeckId ?? 'memory-hierarchy',
          transIdx,
          sourceLang,
          targetLang
        );
        const pngBytes = await renderSampleSlideToPngBytes(pair.translated, targetIsRtl);
        const png = await outDoc.embedPng(pngBytes);
        drawFittedImageOrPage(
          page,
          png,
          (x, y, w, h) => page.drawImage(png, { x, y, width: w, height: h }),
          RIGHT_X,
          PANE_Y,
          PANE_W,
          PANE_H
        );
      } else if (transSrcDoc && transIdx >= 0 && transIdx < transSrcDoc.getPageCount()) {
        const [embedded] = await outDoc.embedPages([transSrcDoc.getPages()[transIdx]]);
        drawFittedImageOrPage(
          page,
          embedded,
          (x, y, w, h) => page.drawPage(embedded, { x, y, width: w, height: h }),
          RIGHT_X,
          PANE_Y,
          PANE_W,
          PANE_H
        );
      }
    } else {
      page.drawRectangle({
        x: RIGHT_X,
        y: PANE_Y,
        width: PANE_W,
        height: PANE_H,
        color: panelColor,
        borderColor: lineColor,
        borderWidth: 1,
      });
      page.drawText('Not translated yet', {
        x: RIGHT_X + PANE_W / 2 - 54,
        y: PANE_Y + PANE_H / 2 - 5,
        size: 13,
        font: fontBold,
        color: mutedColor,
      });
    }

    // Footer bar with Slide Dictionary logo + "Made by Slide Dictionary"
    page.drawRectangle({ x: 0, y: 0, width: SHEET_W, height: FOOTER_H, color: panelColor });
    page.drawLine({
      start: { x: 0, y: FOOTER_H },
      end: { x: SHEET_W, y: FOOTER_H },
      thickness: 1.5,
      color: lineColor,
    });

    // Subtle green progress hairline at the very bottom
    const frac = (i + 1) / totalPages;
    page.drawRectangle({ x: 0, y: 0, width: SHEET_W * frac, height: 3, color: greenColor });

    let brandX = MARGIN_X;
    if (logoImg) {
      page.drawImage(logoImg, {
        x: brandX,
        y: 10,
        width: 24,
        height: 24,
      });
      brandX += 32;
    }

    page.drawText('Made by Slide Dictionary', {
      x: brandX,
      y: 17,
      size: 12.5,
      font: fontBold,
      color: whiteColor,
    });

    const pageLabel = `Page ${i + 1} / ${totalPages}`;
    const labelW = fontRegular.widthOfTextAtSize(pageLabel, 12);
    page.drawText(pageLabel, {
      x: SHEET_W - MARGIN_X - labelW,
      y: 17,
      size: 12,
      font: fontRegular,
      color: mutedColor,
    });
  }

  const pdfBytes = await outDoc.save();
  const blob = new Blob([pdfBytes as unknown as BlobPart], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const safeName = title.replace(/[<>:"/\\|?*]+/g, '_').trim() || 'Slide_Dictionary';
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `${safeName} - Side by Side.pdf`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
