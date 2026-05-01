import { ViewStyle } from 'react-native';

export const shadows: Record<string, ViewStyle> = {
  none: {},
  hover: {
    shadowColor: 'rgba(74, 66, 56, 1)',
    shadowOffset: { width: 0, height: 8 },
    shadowRadius: 30,
    shadowOpacity: 0.07,
    elevation: 4,
  },
  pressed: {
    shadowColor: 'rgba(168, 107, 107, 1)',
    shadowOffset: { width: 0, height: 4 },
    shadowRadius: 16,
    shadowOpacity: 0.25,
    elevation: 6,
  },
};
