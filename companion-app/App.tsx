import React from 'react';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { ThemeProvider } from './src/design/ThemeProvider';
import { RootNavigator } from './src/ui/navigation/RootNavigator';
import { HydrationGate } from './src/ui/HydrationGate';

export default function App() {
  return (
    <SafeAreaProvider>
      <ThemeProvider>
        <HydrationGate>
          <RootNavigator />
        </HydrationGate>
        <StatusBar style="dark" />
      </ThemeProvider>
    </SafeAreaProvider>
  );
}
