/**
 * Pure order helpers for the split PDF reader.
 *
 * Orders are arrays of physical page indices. `translatedOrder` normally
 * mirrors the original page order; users can reorder either pane. Re-translation
 * needs to know whether the target page still exists in the translated PDF
 * (replace in place) or was deleted earlier (restore at its original slot and
 * shift lower pages back down).
 */

export interface RetranslatePlan {
  action: 'replace' | 'restore';
  targetPos: number;
  nextOrder: number[];
}

/**
 * Computes where a newly re-translated page should go in `transOrder`:
 * - If that original page already exists in `transOrder`, replace it in place.
 * - If it was deleted earlier (causing lower pages to shift up), insert it back
 *   at its original position relative to `origOrder`, pushing lower pages down.
 */
export function computeRetranslatedOrder(
  transOrder: number[],
  origOrder: number[],
  targetOrigIdx: number
): RetranslatePlan {
  const existingPos = transOrder.indexOf(targetOrigIdx);
  if (existingPos !== -1) {
    return {
      action: 'replace',
      targetPos: existingPos,
      nextOrder: [...transOrder],
    };
  }

  const origPos = origOrder.indexOf(targetOrigIdx);
  const nextOrder = [...transOrder];
  const insertAt = nextOrder.findIndex((id) => origOrder.indexOf(id) > origPos);
  const targetPos = insertAt === -1 ? nextOrder.length : insertAt;
  nextOrder.splice(targetPos, 0, targetOrigIdx);
  return {
    action: 'restore',
    targetPos,
    nextOrder,
  };
}

/** Returns the order with the selected display positions removed. */
export function computeOrderAfterDeletion(
  order: number[],
  positions: number[]
): number[] {
  const remove = new Set(positions);
  return order.filter((_, pos) => !remove.has(pos));
}