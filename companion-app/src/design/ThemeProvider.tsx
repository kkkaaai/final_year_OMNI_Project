import React, { createContext, useContext, ReactNode } from 'react';
import {
  useFonts,
  Fraunces_400Regular,
  Fraunces_500Medium,
  Fraunces_600SemiBold,
  Fraunces_700Bold,
} from '@expo-google-fonts/fraunces';
import { theme, Theme } from './theme';

const ThemeContext = createContext<Theme>(theme);

export const useTheme = () => useContext(ThemeContext);

interface ThemeProviderProps {
  children: ReactNode;
}

export const ThemeProvider: React.FC<ThemeProviderProps> = ({ children }) => {
  // Fire-and-forget: Fraunces swaps in once available. We don't block the
  // UI on Google Fonts — system fonts render first, Fraunces replaces them
  // when the stylesheet lands.
  useFonts({
    Fraunces_400Regular,
    Fraunces_500Medium,
    Fraunces_600SemiBold,
    Fraunces_700Bold,
  });

  return <ThemeContext.Provider value={theme}>{children}</ThemeContext.Provider>;
};
