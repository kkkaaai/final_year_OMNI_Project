export const colors = {
  warmth: '#A86B6B',
  warmthLight: '#C49090',
  warmthGlow: '#F0DEDE',
  warmthDeep: '#8B5252',

  cream: '#F9F6F2',
  creamMid: '#F0ECE6',
  sand: '#E0D9D0',
  stone: '#B0A899',
  bark: '#7A7062',
  earth: '#4A4238',
  night: '#1E1A15',

  sage: '#6B9E73',
  sageLight: '#C2DFC6',
  sky: '#5A8FA8',
  skyLight: '#B8D8E8',
  berry: '#C47A50',
  amber: '#C4A84E',

  white: '#FFFFFF',
} as const;

export type ColorName = keyof typeof colors;
export type ColorValue = (typeof colors)[ColorName];
