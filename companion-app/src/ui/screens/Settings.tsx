import React, { useState } from 'react';
import { ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, Divider } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { radii } from '../../design/radii';
import { useAuthStore } from '../../state/authStore';
import { useChatStore } from '../../state/chatStore';
import { DEFAULT_SERVER_URL, useSettingsStore } from '../../state/settingsStore';

export const Settings: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  const signOut = useAuthStore((s) => s.signOut);
  const resetChat = useChatStore((s) => s.reset);

  const serverUrl = useSettingsStore((s) => s.serverUrl);
  const setServerUrl = useSettingsStore((s) => s.setServerUrl);
  const resetServerUrl = useSettingsStore((s) => s.resetServerUrl);

  const [draftUrl, setDraftUrl] = useState(serverUrl);

  const saveUrl = () => {
    const trimmed = draftUrl.trim();
    if (trimmed && trimmed !== serverUrl) setServerUrl(trimmed);
  };

  const resetUrl = () => {
    resetServerUrl();
    setDraftUrl(DEFAULT_SERVER_URL);
  };

  const doSignOut = () => {
    resetChat();
    signOut();
  };

  return (
    <SafeAreaView style={styles.safe} edges={['bottom']}>
      <ScrollView contentContainerStyle={styles.body}>
        <Section title="account">
          <View style={styles.row}>
            <Text style={styles.label}>signed in as</Text>
            <Text style={styles.value}>{user?.email ?? '—'}</Text>
          </View>
          <Button label="sign out" variant="secondary" onPress={doSignOut} />
        </Section>

        <Divider />

        <Section title="server">
          <Text style={styles.hint}>
            where the companion app reaches your agent. default is the hosted omni-brain.
          </Text>
          <TextInput
            style={styles.input}
            value={draftUrl}
            onChangeText={setDraftUrl}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            placeholder="https://omni-brain.fly.dev"
            placeholderTextColor={colors.stone}
            onBlur={saveUrl}
          />
          <View style={styles.rowButtons}>
            <Button label="save" onPress={saveUrl} />
            <Button label="reset" variant="ghost" onPress={resetUrl} />
          </View>
        </Section>
      </ScrollView>
    </SafeAreaView>
  );
};

const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <View style={styles.section}>
    <Text style={styles.sectionTitle}>{title}</Text>
    <View style={styles.sectionBody}>{children}</View>
  </View>
);

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.cream },
  body: {
    padding: spacing.lg,
    gap: spacing.lg,
  },
  section: {
    gap: spacing.sm,
  },
  sectionTitle: {
    ...typography.label,
  },
  sectionBody: {
    gap: spacing.sm,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: spacing.xs,
  },
  rowButtons: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  label: {
    ...typography.bodySmall,
  },
  value: {
    ...typography.body,
    color: colors.night,
  },
  hint: {
    ...typography.bodySmall,
  },
  input: {
    ...typography.body,
    backgroundColor: colors.white,
    borderWidth: 1,
    borderColor: colors.sand,
    borderRadius: radii.default,
    paddingHorizontal: spacing.md,
    paddingVertical: 12,
    color: colors.night,
  },
});
