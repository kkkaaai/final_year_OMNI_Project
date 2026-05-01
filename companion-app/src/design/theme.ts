import { colors } from './colors';
import { typography, fontFamily } from './typography';
import { spacing } from './spacing';
import { radii } from './radii';
import { shadows } from './shadows';

export const theme = {
  colors,
  typography,
  fontFamily,
  spacing,
  radii,
  shadows,
} as const;

export type Theme = typeof theme;

export { colors, typography, fontFamily, spacing, radii, shadows };
