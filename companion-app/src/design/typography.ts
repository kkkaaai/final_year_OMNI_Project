import { TextStyle } from 'react-native';
import { colors } from './colors';

export const fontFamily = {
  display: 'Fraunces_600SemiBold',
  displayRegular: 'Fraunces_400Regular',
  displayMedium: 'Fraunces_500Medium',
  displayBold: 'Fraunces_700Bold',
  body: 'System',
} as const;

export const typography: Record<string, TextStyle> = {
  h1: {
    fontFamily: fontFamily.display,
    fontSize: 48,
    lineHeight: 48 * 1.1,
    letterSpacing: -0.96,
    color: colors.night,
  },
  h2: {
    fontFamily: fontFamily.display,
    fontSize: 36,
    lineHeight: 36 * 1.15,
    letterSpacing: -0.36,
    color: colors.night,
  },
  h3: {
    fontFamily: fontFamily.display,
    fontSize: 24,
    lineHeight: 24 * 1.2,
    letterSpacing: -0.24,
    color: colors.night,
  },
  h4: {
    fontFamily: fontFamily.display,
    fontSize: 20,
    lineHeight: 20 * 1.3,
    color: colors.night,
  },
  body: {
    fontFamily: fontFamily.body,
    fontSize: 16,
    lineHeight: 16 * 1.7,
    color: colors.earth,
  },
  bodySmall: {
    fontFamily: fontFamily.body,
    fontSize: 14,
    lineHeight: 14 * 1.6,
    color: colors.bark,
  },
  caption: {
    fontFamily: fontFamily.body,
    fontSize: 13,
    fontWeight: '500',
    lineHeight: 13 * 1.5,
    color: colors.stone,
  },
  label: {
    fontFamily: fontFamily.body,
    fontSize: 12,
    fontWeight: '600',
    letterSpacing: 0.14 * 12,
    color: colors.warmth,
    textTransform: 'uppercase',
  },
  meta: {
    fontFamily: fontFamily.body,
    fontSize: 11.5,
    fontWeight: '600',
    letterSpacing: 0.12 * 11.5,
    color: colors.stone,
  },
  tag: {
    fontFamily: fontFamily.body,
    fontSize: 12,
    fontWeight: '600',
    color: colors.warmthDeep,
  },
  button: {
    fontFamily: fontFamily.body,
    fontSize: 14.72,
    fontWeight: '600',
  },
};

export type TypographyVariant = keyof typeof typography;
