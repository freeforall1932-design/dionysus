/**
 * Tiny matrix helper so geometry math also works in environments without
 * DOMMatrix (and so it can be unit-tested in Node).
 *
 * A 2D affine matrix is [a, b, c, d, e, f]:
 *   x' = a*x + c*y + e
 *   y' = b*x + d*y + f
 */

export type Mat2D = [number, number, number, number, number, number];

export const IDENTITY: Mat2D = [1, 0, 0, 1, 0, 0];

export function multiply(m: Mat2D, n: Mat2D): Mat2D {
  return [
    m[0] * n[0] + m[2] * n[1],
    m[1] * n[0] + m[3] * n[1],
    m[0] * n[2] + m[2] * n[3],
    m[1] * n[2] + m[3] * n[3],
    m[0] * n[4] + m[2] * n[5] + m[4],
    m[1] * n[4] + m[3] * n[5] + m[5],
  ];
}

export function invert(m: Mat2D): Mat2D | null {
  const det = m[0] * m[3] - m[1] * m[2];
  if (!Number.isFinite(det) || Math.abs(det) < 1e-12) return null;
  const inv = 1 / det;
  return [
    m[3] * inv,
    -m[1] * inv,
    -m[2] * inv,
    m[0] * inv,
    (m[2] * m[5] - m[3] * m[4]) * inv,
    (m[1] * m[4] - m[0] * m[5]) * inv,
  ];
}

export function apply(m: Mat2D, x: number, y: number): [number, number] {
  return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];
}

/** Rotation in degrees (clockwise, screen coordinates), normalised to 0/90/180/270. */
export function rotationDegrees(m: Mat2D): number {
  const angle = (Math.atan2(m[1], m[0]) * 180) / Math.PI;
  const normalised = ((Math.round(angle / 90) * 90) % 360 + 360) % 360;
  return normalised;
}

/** Parse `matrix(a,b,c,d,e,f)`, `matrix3d(...)` (2D part) or `none`. */
export function parseCssTransform(value: string | null | undefined): Mat2D | null {
  if (!value || value === "none") return null;
  const match = value.match(/matrix(3d)?\(([^)]+)\)/);
  if (!match) return null;
  const parts = match[2]!.split(",").map((part) => Number.parseFloat(part.trim()));
  if (parts.some((part) => !Number.isFinite(part))) return null;
  if (match[1]) {
    if (parts.length < 16) return null;
    // matrix3d is column-major: m11 m12 m13 m14 m21 m22 ...
    const [m11, m12, , , m21, m22, , , , , , , m41, m42] = parts as number[];
    return [m11!, m12!, m21!, m22!, m41!, m42!];
  }
  if (parts.length < 6) return null;
  return [parts[0]!, parts[1]!, parts[2]!, parts[3]!, parts[4]!, parts[5]!];
}

/** Read the composed transform of an element relative to its offsetParent chain. */
export function composedTransform(element: Element | null): Mat2D {
  let matrix: Mat2D = IDENTITY;
  let node: Element | null = element;
  let depth = 0;
  while (node && depth < 12) {
    const style = typeof getComputedStyle === "function" ? getComputedStyle(node) : null;
    const parsed = parseCssTransform(style?.transform);
    if (parsed) matrix = multiply(matrix, parsed);
    if (style?.rotate && style.rotate !== "none") {
      const degrees = Number.parseFloat(style.rotate);
      if (Number.isFinite(degrees) && Math.abs(degrees % 90) < 0.5) {
        const rad = (degrees * Math.PI) / 180;
        matrix = multiply(matrix, [
          Math.cos(rad),
          Math.sin(rad),
          -Math.sin(rad),
          Math.cos(rad),
          0,
          0,
        ]);
      }
    }
    node = node.parentElement;
    depth += 1;
  }
  return matrix;
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

export function roundTo(value: number, digits = 2): number {
  const factor = 10 ** digits;
  return Math.round(value * factor) / factor;
}
