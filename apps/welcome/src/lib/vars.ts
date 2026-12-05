import type { CSSProperties } from "react";

/** Inline CSS custom properties, for example vars({ "--i": 3 }) */
export function vars(values: Record<`--${string}`, string | number>): CSSProperties {
  return values as CSSProperties;
}
