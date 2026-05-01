import React, { useState } from 'react';
import { View, Text, TextInput, StyleSheet, Alert } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { Label, Button } from '../../ui/components';
import { useOAuthStore } from '../../state/oauthStore';
import { connectGoogle, disconnectGoogle, GMAIL_SCOPES } from '../../core/auth/googleOAuth';

export const GmailConfigScreen: React.FC = () => {
  const clientId = useOAuthStore((s) => s.googleClientId);
  const setClientId = useOAuthStore((s) => s.setGoogleClientId);
  const tokens = useOAuthStore((s) => s.google);
  const [connecting, setConnecting] = useState(false);

  const connect = async () => {
    setConnecting(true);
    try {
      await connectGoogle({ scopes: GMAIL_SCOPES });
    } catch (err) {
      Alert.alert('Gmail connect failed', err instanceof Error ? err.message : String(err));
    } finally {
      setConnecting(false);
    }
  };

  const hasGmailScope = tokens?.scopes.some((s) => s.endsWith('gmail.compose')) ?? false;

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
        Create one in Google Cloud Console → Credentials → OAuth 2.0 Client ID (iOS). Shared with
        Google Calendar.
      </Text>

      <View style={styles.spacer} />

      {hasGmailScope ? (
        <>
          <Text style={typography.body}>Connected. Press the pebble to draft an email.</Text>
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
