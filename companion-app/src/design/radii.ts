export const radii = {
  sm: 6,
  md: 10,
  default: 12,
  lg: 14,
  xl: 16,
  xxl: 20,
  full: 9999,
} as const;

export type RadiusToken = keyof typeof radii;
