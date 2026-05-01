import React, { useState } from 'react';
import { View, Text, TextInput, StyleSheet, Alert } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { Label, Button } from '../../ui/components';
import { useOAuthStore } from '../../state/oauthStore';
import { connectGoogle, disconnectGoogle, GCAL_SCOPES } from '../../core/auth/googleOAuth';

export const GCalConfigScreen: React.FC = () => {
  const clientId = useOAuthStore((s) => s.googleClientId);
  const setClientId = useOAuthStore((s) => s.setGoogleClientId);
  const tokens = useOAuthStore((s) => s.google);
  const [connecting, setConnecting] = useState(false);

  const connect = async () => {
    setConnecting(true);
    try {
      await connectGoogle({ scopes: GCAL_SCOPES });
    } catch (err) {
      Alert.alert(
        'Calendar connect failed',
        err instanceof Error ? err.message : String(err)
      );
    } finally {
      setConnecting(false);
    }
  };

  const hasCalendarScope =
    tokens?.scopes.some((s) => s.endsWith('calendar.events')) ?? false;

  return (
    <View style={styles.container}>
      <Label>Google client ID</Label>
      <TextInput
        style={styles.input}
        value={clientId}
        onChangeText={setClientId}
        placeholder="xxxx.apps.googleusercontent.com"
        placeholderTextColor={colors.stone}
        autoCapitalize="none"
        autoCorrect={false}
      />
      <Text style={typography.bodySmall}>
        Shared with Gmail — one client ID covers both scopes.
      </Text>

      <View style={styles.spacer} />

      {hasCalendarScope ? (
        <>
          <Text style={typography.body}>
            Connected. Events land on your primary calendar, starting{' '}
            {plural(5, 'minute')} from now, lasting an hour.
          </Text>
          <View style={styles.spacer} />
          <Button label="Disconnect Google" variant="ghost" onPress={disconnectGoogle} />
        </>
      ) : (
        <Button
          label={connecting ? 'Opening browser…' : 'Connect Google account'}
          onPress={connect}
          disabled={!clientId || connecting}
        />
      )}
    </View>
  );
};

function plural(n: number, unit: string): string {
  return `${n} ${unit}${n === 1 ? '' : 's'}`;
}

const styles = StyleSheet.create({
  container: {
    gap: spacing.sm,
  },
  input: {
    ...typography.body,
    color: colors.night,
    backgroundColor: colors.cream,
    borderColor: colors.sand,
    borderWidth: 1.5,
    borderRadius: radii.default,
    paddingHorizontal: 18,
    paddingVertical: 12,
  },
  spacer: {
    height: spacing.md,
  },
});
