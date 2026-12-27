# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Slide Dictionary Contributors
# See LICENSE and THIRD_PARTY_NOTICES.md for full attribution and license terms.
"""Smart PDF image and under-image caption detector for Slide Dictionary (offline, no Tesseract needed).

Faithful Python/PyMuPDF port of the PageLens detection engine:
- Filters out PowerPoint/Keynote/Google Slides full-page background images behind text
- Filters out split heading drop-shadow / soft-mask / flat overlay tiles
- Filters out thin decorative rules and divider shadows
- Filters out tiny icons and optional 1-bit stencil masks
- Groups text items into isolated horizontal segments so side columns never merge
- Extracts multi-line captions strictly underneath each real content image
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, asdict
from typing import Any

import pymupdf as fz

CAPTION_PREFIX_RE = re.compile(
    r"^(fig(ure)?|table|diagram|chart|image|photo|plate|exhibit|source|note|caption|illustration|example)\b",
    re.I,
)
LONE_PAGE_NUM_RE = re.compile(r"^\d{1,4}$")


@dataclass
class RectNorm:
    x: float
    y: float
    width: float
    height: float

    @property
    def x1(self) -> float:
        return self.x + self.width

    @property
    def y1(self) -> float:
        return self.y + self.height

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)


@dataclass
class TextSegment:
    text: str
    rect: RectNorm
    font_height_norm: float
    size_pt: float = 10.0


@dataclass
class PixelStats:
    transparent_ratio: float = 0.0
    avg_alpha: float = 1.0
    is_monochrome: bool = False
    color_std_dev: float = 40.0


@dataclass
class DetectedImage:
    id: str
    page_number: int
    xref: int
    name: str
    bbox_pt: tuple[float, float, float, float]
    bbox: RectNorm
    width_px: int
    height_px: int
    rendered_width_pt: float
    rendered_height_pt: float
    coverage: float
    is_mask: bool
    is_solid_mask: bool
    global_occurrences: int
    overlapping_text_chars: float
    text_overlap_ratio: float
    horizontal_text_span_ratio: float
    transparent_ratio: float
    avg_alpha: float
    is_monochrome: bool
    color_std_dev: float
    is_slide_background: bool
    is_text_overlay: bool
    is_thin_divider: bool
    is_full_page_scan: bool
    caption_text: str | None = None
    caption_lines: list[str] = field(default_factory=list)
    caption_bbox: RectNorm | None = None
    caption_bbox_pt: tuple[float, float, float, float] | None = None
    caption_source: str | None = None
    filter_reason: str | None = None
    filter_label: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PageDetection:
    page_number: int
    width_pt: float
    height_pt: float
    text_char_count: int
    content_images: list[DetectedImage]
    ignored_images: list[DetectedImage]
    text_segments: list[TextSegment] = field(default_factory=list)

    @property
    def has_images(self) -> bool:
        return len(self.content_images) > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "page_number": self.page_number,
            "width_pt": round(self.width_pt, 1),
            "height_pt": round(self.height_pt, 1),
            "text_char_count": self.text_char_count,
            "has_images": self.has_images,
            "content_image_count": len(self.content_images),
            "ignored_image_count": len(self.ignored_images),
            "content_images": [img.to_dict() for img in self.content_images],
            "ignored_images": [img.to_dict() for img in self.ignored_images],
        }


@dataclass
class DetectionConfig:
    min_dimension_px: int = 24
    include_masks: bool = False
    exclude_backgrounds: bool = True
    exclude_text_overlays: bool = True
    exclude_thin_dividers: bool = True
    exclude_repeated: bool = False


def _merged_interval_length(intervals: list[tuple[float, float]]) -> float:
    if not intervals:
        return 0.0
    sorted_iv = sorted(intervals, key=lambda p: p[0])
    total = 0.0
    cur_s, cur_e = sorted_iv[0]
    for s, e in sorted_iv[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            total += cur_e - cur_s
            cur_s, cur_e = s, e
    total += cur_e - cur_s
    return total


def _extract_text_boxes(page: fz.Page) -> tuple[list[dict[str, Any]], int]:
    """Extract normalized word/span bounding boxes with ascender/descender padding."""
    pw = max(1.0, float(page.rect.width))
    ph = max(1.0, float(page.rect.height))
    pr = page.rect

    raw = page.get_text("dict", flags=fz.TEXTFLAGS_TEXT)
    boxes: list[dict[str, Any]] = []
    total_chars = 0

    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text_raw = span.get("text", "")
                compact = re.sub(r"\s+", "", text_raw)
                if not compact:
                    continue
                total_chars += len(compact)
                trimmed = text_raw.strip()
                if not trimmed:
                    continue

                x0, y0, x1, y1 = span.get("bbox", (0, 0, 0, 0))
                size_pt = max(6.0, float(span.get("size", 10.0)))
                # Normalize relative to page rect (handles non-zero MediaBox/CropBox origins)
                nx0 = max(0.0, min(1.0, (x0 - pr.x0) / pw))
                nx1 = max(0.0, min(1.0, (x1 - pr.x0) / pw))
                # Light vertical padding for ascenders/descenders and drop-shadow blur
                ny0 = max(0.0, min(1.0, (y0 - size_pt * 0.15 - pr.y0) / ph))
                ny1 = max(0.0, min(1.0, (y1 + size_pt * 0.12 - pr.y0) / ph))
                if nx1 > nx0 and ny1 > ny0:
                    boxes.append(
                        {
                            "rect": RectNorm(nx0, ny0, nx1 - nx0, ny1 - ny0),
                            "char_count": len(compact),
                            "text": trimmed,
                            "size_pt": size_pt,
                        }
                    )
    return boxes, total_chars


def _group_text_boxes_into_segments(boxes: list[dict[str, Any]]) -> list[TextSegment]:
    """Group spans into isolated horizontal segments so columns never merge."""
    if not boxes:
        return []

    sorted_boxes = sorted(
        boxes, key=lambda b: (b["rect"].y + b["rect"].height / 2.0, b["rect"].x)
    )
    rows: list[list[dict[str, Any]]] = []
    for box in sorted_boxes:
        cy = box["rect"].y + box["rect"].height / 2.0
        target = None
        for row in reversed(rows[-6:]):
            ref = row[0]["rect"]
            ref_cy = ref.y + ref.height / 2.0
            tol = max(0.009, min(box["rect"].height, ref.height) * 0.52)
            if abs(cy - ref_cy) <= tol:
                target = row
                break
        if target is not None:
            target.append(box)
        else:
            rows.append([box])

    segments: list[TextSegment] = []
    for row in rows:
        row.sort(key=lambda b: b["rect"].x)
        group: list[dict[str, Any]] = [row[0]]
        for cur in row[1:]:
            prev = group[-1]
            gap = cur["rect"].x - prev["rect"].x1
            avg_char_w = max(0.004, prev["rect"].width / max(1, len(prev["text"])))
            max_inline_gap = max(0.038, avg_char_w * 3.8)
            if gap <= max_inline_gap:
                group.append(cur)
            else:
                segments.append(_merge_group(group))
                group = [cur]
        segments.append(_merge_group(group))

    return [s for s in segments if s.text]


def _merge_group(group: list[dict[str, Any]]) -> TextSegment:
    min_x = min(b["rect"].x for b in group)
    min_y = min(b["rect"].y for b in group)
    max_x = max(b["rect"].x1 for b in group)
    max_y = max(b["rect"].y1 for b in group)
    height_sum = sum(b["rect"].height for b in group)
    size_sum = sum(b["size_pt"] for b in group)

    parts: list[str] = []
    for i, b in enumerate(group):
        txt = b["text"]
        if i == 0:
            parts.append(txt)
        else:
            prev = group[i - 1]
            gap = b["rect"].x - prev["rect"].x1
            needs_space = (
                not parts[-1].endswith(" ")
                and not txt.startswith(" ")
                and gap > 0.0025
            )
            parts.append((" " if needs_space else "") + txt)

    merged_text = re.sub(r"\s+", " ", "".join(parts)).strip()
    n = max(1, len(group))
    return TextSegment(
        text=merged_text,
        rect=RectNorm(min_x, min_y, max(0.0, max_x - min_x), max(0.0, max_y - min_y)),
        font_height_norm=height_sum / n,
        size_pt=size_sum / n,
    )


def _measure_text_overlap(
    image_box: RectNorm, text_boxes: list[dict[str, Any]]
) -> tuple[float, float, float]:
    """Return (overlapping_text_chars, text_overlap_ratio, horizontal_text_span_ratio)."""
    img_area = image_box.area
    if img_area <= 0 or image_box.width <= 0 or not text_boxes:
        return 0.0, 0.0, 0.0

    overlapping_chars = 0.0
    total_overlap_area = 0.0
    h_intervals: list[tuple[float, float]] = []

    for tb in text_boxes:
        r: RectNorm = tb["rect"]
        tb_area = r.area
        if tb_area <= 0:
            continue
        ix0 = max(image_box.x, r.x)
        iy0 = max(image_box.y, r.y)
        ix1 = min(image_box.x1, r.x1)
        iy1 = min(image_box.y1, r.y1)
        if ix1 <= ix0 or iy1 <= iy0:
            continue
        inter = (ix1 - ix0) * (iy1 - iy0)
        frac_of_text = min(1.0, inter / tb_area)
        overlapping_chars += tb["char_count"] * frac_of_text
        total_overlap_area += inter
        h_intervals.append((ix0, ix1))

    covered_width = _merged_interval_length(h_intervals)
    return (
        round(overlapping_chars, 1),
        min(1.0, total_overlap_area / img_area),
        min(1.0, covered_width / image_box.width),
    )


def _compute_pixel_stats(doc: fz.Document, xref: int, smask: int = 0) -> PixelStats:
    """Inspect image pixels (and optional PDF SMask) using PyMuPDF Pixmap only."""
    if xref <= 0:
        return PixelStats()
    try:
        pix = fz.Pixmap(doc, xref)
        # Attach soft-mask alpha channel if present (critical for PowerPoint drop shadows)
        if smask > 0:
            try:
                mask_pix = fz.Pixmap(doc, smask)
                if pix.width == mask_pix.width and pix.height == mask_pix.height:
                    if pix.colorspace and pix.colorspace.n != 3:
                        pix = fz.Pixmap(fz.csRGB, pix)
                    pix = fz.Pixmap(pix, mask_pix)
            except Exception:
                pass

        if pix.colorspace and pix.colorspace.n not in (1, 3):
            pix = fz.Pixmap(fz.csRGB, pix)

        w, h = pix.width, pix.height
        if w <= 0 or h <= 0:
            return PixelStats()

        stride_x = max(1, w // 40)
        stride_y = max(1, h // 40)
        n = pix.n
        has_alpha = bool(pix.alpha)
        samples = pix.samples

        total = 0
        transparent = 0
        alpha_sum = 0.0
        visible = 0
        mono = 0
        r_sum = g_sum = b_sum = 0.0
        r_sq = g_sq = b_sq = 0.0

        row_stride = pix.stride
        for y in range(0, h, stride_y):
            row_off = y * row_stride
            for x in range(0, w, stride_x):
                idx = row_off + x * n
                if idx + n > len(samples):
                    continue
                total += 1
                if n == 1:
                    r = g = b = samples[idx]
                    a = 255
                elif n == 2:
                    r = g = b = samples[idx]
                    a = samples[idx + 1]
                elif n == 3:
                    r, g, b = samples[idx], samples[idx + 1], samples[idx + 2]
                    a = 255
                else:
                    r, g, b, a = samples[idx], samples[idx + 1], samples[idx + 2], samples[idx + 3]

                if not has_alpha and n not in (2, 4):
                    a = 255

                alpha_sum += a
                if a < 245:
                    transparent += 1
                if a > 15:
                    visible += 1
                    spread = max(abs(r - g), abs(g - b), abs(r - b))
                    if spread <= 12:
                        mono += 1
                    r_sum += r
                    g_sum += g
                    b_sum += b
                    r_sq += r * r
                    g_sq += g * g
                    b_sq += b * b

        std_dev = 0.0
        if visible > 0:
            rm, gm, bm = r_sum / visible, g_sum / visible, b_sum / visible
            rv = max(0.0, r_sq / visible - rm * rm)
            gv = max(0.0, g_sq / visible - gm * gm)
            bv = max(0.0, b_sq / visible - bm * bm)
            std_dev = (math.sqrt(rv) + math.sqrt(gv) + math.sqrt(bv)) / 3.0

        return PixelStats(
            transparent_ratio=(transparent / total) if total else 0.0,
            avg_alpha=(alpha_sum / (total * 255.0)) if total else 1.0,
            is_monochrome=(mono / visible >= 0.92) if visible else True,
            color_std_dev=std_dev,
        )
    except Exception:
        return PixelStats()


def extract_caption_under_image(
    img: DetectedImage,
    other_images: list[DetectedImage],
    segments: list[TextSegment],
    page_rect: fz.Rect,
    repeated_footer_keys: set[str] | None = None,
) -> tuple[str | None, list[str], RectNorm | None, tuple[float, float, float, float] | None]:
    """Extract text positioned strictly underneath a content image (never side text or footers)."""
    if not segments:
        return None, [], None, None

    img_left = img.bbox.x
    img_right = img.bbox.x1
    img_bottom = img.bbox.y1
    img_width = img.bbox.width
    img_center_x = (img_left + img_right) / 2.0

    # Stop before the nearest substantive content image sitting directly below this one
    next_image_top = 1.0
    for other in other_images:
        if other.id == img.id or other.coverage < 0.015:
            continue
        if other.bbox.y < img_bottom - 0.01:
            continue
        h_overlap = min(img_right, other.bbox.x1) - max(img_left, other.bbox.x)
        if h_overlap > 0.03:
            next_image_top = min(next_image_top, other.bbox.y)

    pad_x = min(0.12, max(0.035, img_width * 0.25))
    max_overhang = max(0.12, img_width * 0.45)
    first_line_max_gap = 0.16

    candidates: list[TextSegment] = []
    for seg in segments:
        seg_bottom = seg.rect.y1
        if seg.rect.y < img_bottom - 0.04:
            continue
        if seg_bottom <= img_bottom + 0.004:
            continue
        if seg.rect.y >= next_image_top - 0.004:
            continue
        if seg.rect.y - img_bottom > first_line_max_gap + 0.18:
            continue

        seg_left = seg.rect.x
        seg_right = seg.rect.x1
        seg_width = max(0.001, seg.rect.width)
        seg_center_x = (seg_left + seg_right) / 2.0

        # Ignore lone page numbers and repeated deck footers at bottom edge
        if seg.rect.y >= 0.86 and LONE_PAGE_NUM_RE.match(seg.text.strip()):
            continue
        seg_norm_key = re.sub(r"\s+", " ", seg.text.strip()).lower()
        is_cap_hint = bool(CAPTION_PREFIX_RE.match(seg.text))
        if repeated_footer_keys and seg.rect.y >= 0.84 and not is_cap_hint and seg_norm_key in repeated_footer_keys:
            continue
        # Bottom slide footer band: never grab author/course-code footers unless explicitly labeled Figure/Table/চিত্র
        if seg.rect.y >= 0.865 and not is_cap_hint and (seg.rect.y - img_bottom) > 0.04:
            continue

        overlap = min(img_right + pad_x, seg_right) - max(img_left - pad_x, seg_left)
        if overlap <= 0:
            continue
        contained = overlap / seg_width
        left_overhang = max(0.0, img_left - seg_left)
        right_overhang = max(0.0, seg_right - img_right)
        center_under = img_left - 0.035 <= seg_center_x <= img_right + 0.035

        is_cap = bool(CAPTION_PREFIX_RE.match(seg.text))
        is_tightly_under = (seg.rect.y - img_bottom) <= 0.08
        if is_cap:
            allowed_overhang = max(0.28, img_width * 0.85)
            min_contained = 0.28
        elif is_tightly_under:
            allowed_overhang = max(0.18, img_width * 0.60)
            min_contained = 0.36
        else:
            allowed_overhang = max_overhang
            min_contained = 0.42

        if contained < min_contained:
            continue
        if not center_under and contained < 0.60 and not is_cap:
            continue
        if left_overhang > allowed_overhang or right_overhang > allowed_overhang:
            continue

        if seg.rect.y >= 0.90 and seg.rect.y - img_bottom > 0.06 and not is_cap:
            continue
        if (
            seg.rect.y >= 0.90
            and seg.rect.y - img_bottom > 0.045
            and abs(seg_center_x - img_center_x) > 0.12
            and not is_cap
        ):
            continue

        candidates.append(seg)

    if not candidates:
        return None, [], None, None

    candidates.sort(key=lambda s: (s.rect.y, s.rect.x))
    first = candidates[0]
    if first.rect.y - img_bottom > first_line_max_gap:
        return None, [], None, None

    if (
        first.rect.y >= 0.92
        and not CAPTION_PREFIX_RE.match(first.text)
        and first.rect.y - img_bottom > 0.06
    ):
        return None, [], None, None

    selected = [first]
    prev_bottom = first.rect.y1
    base_h = first.font_height_norm

    for seg in candidates[1:]:
        if len(selected) >= 5:
            break
        vgap = seg.rect.y - prev_bottom
        if vgap > max(0.035, base_h * 1.25):
            break
        ratio = (seg.font_height_norm / base_h) if base_h > 0 else 1.0
        if ratio < 0.62 or ratio > 1.5:
            break
        if seg.rect.y >= 0.91 and vgap > 0.018 and not CAPTION_PREFIX_RE.match(seg.text):
            break
        selected.append(seg)
        prev_bottom = max(prev_bottom, seg.rect.y1)

    selected.sort(key=lambda s: (round(s.rect.y / 0.012), s.rect.x))

    min_x = min(s.rect.x for s in selected)
    min_y = min(s.rect.y for s in selected)
    max_x = max(s.rect.x1 for s in selected)
    max_y = max(s.rect.y1 for s in selected)
    lines = [s.text for s in selected]
    text = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if not text:
        return None, [], None, None

    norm_rect = RectNorm(min_x, min_y, max(0.0, max_x - min_x), max(0.0, max_y - min_y))
    pw, ph = float(page_rect.width), float(page_rect.height)
    pt_bbox = (
        page_rect.x0 + min_x * pw,
        page_rect.y0 + min_y * ph,
        page_rect.x0 + max_x * pw,
        page_rect.y0 + max_y * ph,
    )
    return text, lines, norm_rect, pt_bbox


def _classify_filter(img: DetectedImage, cfg: DetectionConfig) -> tuple[str | None, str | None]:
    if img.is_solid_mask:
        return "solid_mask", "Solid color mask"
    if cfg.exclude_backgrounds and img.is_slide_background:
        return (
            "background",
            f"Slide background ({round(img.coverage * 100)}% area behind text)",
        )
    if cfg.exclude_text_overlays and img.is_text_overlay:
        if img.overlapping_text_chars >= 1:
            detail = (
                f"overlaps ~{round(img.overlapping_text_chars)} text chars "
                f"({round(img.horizontal_text_span_ratio * 100)}% width)"
            )
        elif img.horizontal_text_span_ratio > 0.2:
            detail = f"spanned by heading text ({round(img.horizontal_text_span_ratio * 100)}% width)"
        else:
            detail = "soft shadow / low detail"
        return "text_overlay", f"Text shadow / overlay ({detail})"
    if cfg.exclude_thin_dividers and img.is_thin_divider:
        min_pt = round(min(img.rendered_width_pt, img.rendered_height_pt))
        return "thin_divider", f"Thin divider or rule ({min_pt} pt thick)"
    if img.is_mask and not cfg.include_masks:
        return "mask", "1-bit stencil mask"
    if cfg.exclude_repeated and img.global_occurrences > 1:
        return "repeated", f"Repeated across {img.global_occurrences} pages"
    if cfg.min_dimension_px > 0:
        ew = img.width_px if img.width_px > 0 else round(img.rendered_width_pt)
        eh = img.height_px if img.height_px > 0 else round(img.rendered_height_pt)
        if max(ew, eh) < cfg.min_dimension_px:
            return "too_small", f"Smaller than {cfg.min_dimension_px} px ({ew}x{eh})"
    return None, None


def analyze_pdf_pages(
    doc: fz.Document, config: DetectionConfig | None = None
) -> list[PageDetection]:
    """Inspect every page of a PyMuPDF document for real content images and their captions."""
    cfg = config or DetectionConfig()
    global_xref_pages: dict[int, set[int]] = {}
    pixel_cache: dict[tuple[int, int], PixelStats] = {}
    raw_pages: list[tuple[int, fz.Rect, int, list[TextSegment], list[DetectedImage]]] = []

    for idx in range(len(doc)):
        page_num = idx + 1
        page = doc[idx]
        pr = page.rect
        pw, ph = max(1.0, float(pr.width)), max(1.0, float(pr.height))

        text_boxes, text_char_count = _extract_text_boxes(page)
        text_segments = _group_text_boxes_into_segments(text_boxes)

        raw_imgs: list[DetectedImage] = []
        img_infos = page.get_image_info(xrefs=True)
        seen_boxes: set[tuple[int, int, int, int, int]] = set()

        for img_i, info in enumerate(img_infos, start=1):
            bx0, by0, bx1, by1 = info.get("bbox", (0, 0, 0, 0))
            # Clamp to visible page bounds
            cx0 = max(pr.x0, min(pr.x1, float(bx0)))
            cy0 = max(pr.y0, min(pr.y1, float(by0)))
            cx1 = max(pr.x0, min(pr.x1, float(bx1)))
            cy1 = max(pr.y0, min(pr.y1, float(by1)))
            rw_pt = cx1 - cx0
            rh_pt = cy1 - cy0
            if rw_pt <= 1.0 or rh_pt <= 1.0:
                continue

            xref = int(info.get("xref", 0) or 0)
            sig = (xref, round(cx0), round(cy0), round(cx1), round(cy1))
            if sig in seen_boxes:
                continue
            seen_boxes.add(sig)

            norm = RectNorm(
                (cx0 - pr.x0) / pw,
                (cy0 - pr.y0) / ph,
                rw_pt / pw,
                rh_pt / ph,
            )
            coverage = min(1.0, norm.area)
            w_px = int(info.get("width", 0) or 0)
            h_px = int(info.get("height", 0) or 0)
            bpc = int(info.get("bpc", 8) or 8)
            smask = int(info.get("smask", 0) or 0)
            is_mask = bpc == 1 or bool(info.get("colorspace") == 1 and bpc == 1)

            cache_key = (xref, smask)
            if cache_key not in pixel_cache:
                pixel_cache[cache_key] = _compute_pixel_stats(doc, xref, smask)
            stats = pixel_cache[cache_key]

            overlap_chars, overlap_ratio, h_span = _measure_text_overlap(norm, text_boxes)

            min_side_pt = min(rw_pt, rh_pt)
            max_side_pt = max(rw_pt, rh_pt)
            aspect = (max_side_pt / min_side_pt) if min_side_pt > 0 else 999.0

            is_bg = coverage >= 0.78 and text_char_count >= 25
            is_thin = (not is_bg) and (min_side_pt < 16 or (aspect >= 8 and min_side_pt < 28))
            is_soft_shadow = (
                is_mask
                or smask > 0 and stats.transparent_ratio >= 0.12
                or stats.transparent_ratio >= 0.12
                or stats.avg_alpha < 0.88
                or (stats.is_monochrome and stats.color_std_dev < 55)
                or stats.color_std_dev < 22
            )
            is_text_overlay = (not is_bg) and (not is_thin) and (
                (overlap_chars >= 1.2 and overlap_ratio >= 0.10)
                or (norm.height <= 0.20 and h_span >= 0.30 and overlap_ratio >= 0.06)
                or (overlap_chars >= 0.4 and is_soft_shadow)
                or (overlap_chars >= 0.5 and h_span >= 0.65)
                or (coverage < 0.12 and stats.color_std_dev < 10)
            )

            if xref > 0:
                global_xref_pages.setdefault(xref, set()).add(page_num)

            raw_imgs.append(
                DetectedImage(
                    id=f"p{page_num}-img{img_i}",
                    page_number=page_num,
                    xref=xref,
                    name=f"xref_{xref}" if xref > 0 else f"inline_p{page_num}_{img_i}",
                    bbox_pt=(cx0, cy0, cx1, cy1),
                    bbox=norm,
                    width_px=w_px,
                    height_px=h_px,
                    rendered_width_pt=rw_pt,
                    rendered_height_pt=rh_pt,
                    coverage=coverage,
                    is_mask=is_mask,
                    is_solid_mask=False,
                    global_occurrences=1,
                    overlapping_text_chars=overlap_chars,
                    text_overlap_ratio=overlap_ratio,
                    horizontal_text_span_ratio=h_span,
                    transparent_ratio=stats.transparent_ratio,
                    avg_alpha=stats.avg_alpha,
                    is_monochrome=stats.is_monochrome,
                    color_std_dev=stats.color_std_dev,
                    is_slide_background=is_bg,
                    is_text_overlay=is_text_overlay,
                    is_thin_divider=is_thin,
                    is_full_page_scan=(coverage >= 0.70 and not is_bg),
                )
            )

        raw_pages.append((page_num, pr, text_char_count, text_segments, raw_imgs))

    # Identify repeated slide footers (e.g., course codes / author names at bottom of 2+ pages)
    footer_page_hits: dict[str, set[int]] = {}
    for page_num, _pr, _tc, text_segments, _ri in raw_pages:
        for seg in text_segments:
            if seg.rect.y >= 0.84:
                key = re.sub(r"\s+", " ", seg.text.strip()).lower()
                if len(key) >= 3:
                    footer_page_hits.setdefault(key, set()).add(page_num)
    repeated_footer_keys = {k for k, pages in footer_page_hits.items() if len(pages) >= 2}

    results: list[PageDetection] = []
    for page_num, pr, text_char_count, text_segments, raw_imgs in raw_pages:
        content: list[DetectedImage] = []
        ignored: list[DetectedImage] = []
        for img in raw_imgs:
            if img.xref > 0:
                img.global_occurrences = len(global_xref_pages.get(img.xref, {page_num}))
            reason, label = _classify_filter(img, cfg)
            if reason:
                img.filter_reason = reason
                img.filter_label = label
                ignored.append(img)
            else:
                content.append(img)

        # Extract text strictly underneath each remaining real content image
        for img in content:
            cap_text, cap_lines, cap_norm, cap_pt = extract_caption_under_image(
                img, content, text_segments, pr, repeated_footer_keys=repeated_footer_keys
            )
            img.caption_text = cap_text
            img.caption_lines = cap_lines
            img.caption_bbox = cap_norm
            img.caption_bbox_pt = cap_pt
            img.caption_source = "pdf" if cap_text else None

        results.append(
            PageDetection(
                page_number=page_num,
                width_pt=float(pr.width),
                height_pt=float(pr.height),
                text_char_count=text_char_count,
                content_images=content,
                ignored_images=ignored,
                text_segments=text_segments,
            )
        )

    return results
