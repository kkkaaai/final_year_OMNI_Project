import React, { ReactNode, useEffect, useState } from 'react';
import { View, ActivityIndicator, StyleSheet } from 'react-native';
import { colors } from '../design/colors';
import { useSettingsStore } from '../state/settingsStore';
import { useAuthStore } from '../state/authStore';

const stores = [useSettingsStore, useAuthStore];

function allHydrated(): boolean {
  return stores.every((s) => s.persist.hasHydrated());
}

export const HydrationGate: React.FC<{ children: ReactNode }> = ({ children }) => {
  const [ready, setReady] = useState(() => allHydrated());

  useEffect(() => {
    if (ready) return;
    const check = () => {
      if (allHydrated()) setReady(true);
    };
    const unsubs = stores.map((s) => s.persist.onFinishHydration(check));
    check();
    return () => {
      unsubs.forEach((u) => u());
    };
  }, [ready]);

  if (!ready) {
    return (
      <View style={styles.loading}>
        <ActivityIndicator color={colors.warmth} />
      </View>
    );
  }
  return <>{children}</>;
};

const styles = StyleSheet.create({
  loading: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.cream,
  },
});
