import React, { useState } from 'react';
import { View, Text, TextInput, StyleSheet } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { Label, Button } from '../../ui/components';
import { useIntegrationStore } from '../../state/integrationStore';
import { sendToWebhook } from './handler';

export const WebhookConfigScreen: React.FC = () => {
  const config = useIntegrationStore((s) => s.webhookConfig);
  const setConfig = useIntegrationStore((s) => s.setWebhookConfig);
  const [testState, setTestState] = useState<
    { kind: 'idle' } | { kind: 'pending' } | { kind: 'result'; message: string; ok: boolean }
  >({ kind: 'idle' });

  const runTest = async () => {
    setTestState({ kind: 'pending' });
    const result = await sendToWebhook(
      {
        id: `test-${Date.now()}`,
        transcript: 'Hello from OMNI pebble test fire.',
        clip: { pcm: new Uint8Array(0), sampleRate: 16000, bits: 16, channels: 1 },
        timestamp: Date.now(),
        pressDurationMs: 0,
      },
      config
    );
    setTestState({
      kind: 'result',
      ok: result.success,
      message: result.success
        ? result.userMessage ?? 'Webhook accepted the test'
        : result.error ?? 'Webhook failed',
    });
  };

  return (
    <View style={styles.container}>
      <Label>Endpoint</Label>
      <TextInput
        style={styles.input}
        value={config.url}
        onChangeText={(url) => setConfig({ ...config, url })}
        placeholder="https://example.com/pebble"
        placeholderTextColor={colors.stone}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="url"
      />

      <View style={styles.spacer} />

      <Label>Authorization header (optional)</Label>
      <TextInput
        style={styles.input}
        value={config.authHeader ?? ''}
        onChangeText={(authHeader) => setConfig({ ...config, authHeader })}
        placeholder="Bearer …"
        placeholderTextColor={colors.stone}
        autoCapitalize="none"
        autoCorrect={false}
      />

      <View style={styles.spacer} />

      <Text style={typography.bodySmall}>
        Every press will POST JSON (transcript, timestamp, audio metadata) to this URL. Your voice
        always also writes to OMNI-Memory, regardless of which integration is active.
      </Text>

      <View style={styles.spacer} />

      <Button
        label={testState.kind === 'pending' ? 'Testing…' : 'Test fire'}
        variant="secondary"
        onPress={runTest}
        disabled={!config.url || testState.kind === 'pending'}
      />

      {testState.kind === 'result' && (
        <Text style={[typography.bodySmall, testState.ok ? styles.ok : styles.err]}>
          {testState.message}
        </Text>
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
  ok: {
    color: colors.sage,
  },
  err: {
    color: colors.berry,
  },
});
