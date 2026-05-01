import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, PebbleMark } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { radii } from '../../design/radii';
import { useAuthStore } from '../../state/authStore';
import { useSettingsStore, DEFAULT_SERVER_URL } from '../../state/settingsStore';

type Mode = 'login' | 'signup';

export const Login: React.FC = () => {
  const [mode, setMode] = useState<Mode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showServerField, setShowServerField] = useState(false);

  const busy = useAuthStore((s) => s.busy);
  const error = useAuthStore((s) => s.error);
  const login = useAuthStore((s) => s.login);
  const signup = useAuthStore((s) => s.signup);
  const clearError = useAuthStore((s) => s.clearError);

  const serverUrl = useSettingsStore((s) => s.serverUrl);
  const setServerUrl = useSettingsStore((s) => s.setServerUrl);

  const submit = async () => {
    if (!email.trim() || !password) return;
    try {
      if (mode === 'login') {
        await login(email.trim(), password);
      } else {
        await signup(email.trim(), password);
      }
    } catch {
      // error surfaced via store
    }
  };

  const toggleMode = () => {
    clearError();
    setMode(mode === 'login' ? 'signup' : 'login');
  };

  const canSubmit = email.trim().length > 0 && password.length >= 8 && !busy;

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}
      >
        <View style={styles.body}>
          <View style={styles.hero}>
            <PebbleMark size={64} />
            <Text style={styles.title}>omni</Text>
            <Text style={styles.subtitle}>
              {mode === 'login' ? 'sign in to your agent' : 'create your omni account'}
            </Text>
          </View>

          <View style={styles.form}>
            <TextInput
              style={styles.input}
              placeholder="email"
              placeholderTextColor={colors.stone}
              value={email}
              onChangeText={setEmail}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="email-address"
              textContentType="emailAddress"
            />
            <TextInput
              style={styles.input}
              placeholder="password"
              placeholderTextColor={colors.stone}
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              textContentType={mode === 'login' ? 'password' : 'newPassword'}
            />
            {error && <Text style={styles.error}>{error}</Text>}
            <Button
              label={busy ? '…' : mode === 'login' ? 'sign in' : 'create account'}
              onPress={submit}
              disabled={!canSubmit}
            />
            <Button
              label={mode === 'login' ? 'need an account?' : 'already have an account?'}
              variant="ghost"
              onPress={toggleMode}
            />
          </View>

          <View style={styles.serverBlock}>
            <Pressable onPress={() => setShowServerField((v) => !v)} hitSlop={8}>
              <Text style={styles.serverLabel}>
                {showServerField ? 'hide server' : `server: ${prettyHost(serverUrl)}`}
              </Text>
            </Pressable>
            {showServerField && (
              <TextInput
                style={styles.serverInput}
                value={serverUrl}
                onChangeText={setServerUrl}
                autoCapitalize="none"
                autoCorrect={false}
                keyboardType="url"
                placeholder={DEFAULT_SERVER_URL}
                placeholderTextColor={colors.stone}
              />
            )}
          </View>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
};

function prettyHost(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.cream },
  flex: { flex: 1 },
  body: {
    flex: 1,
    paddingHorizontal: spacing.lg,
    justifyContent: 'center',
  },
  hero: {
    alignItems: 'center',
    marginBottom: spacing.xxl,
    gap: spacing.sm,
  },
  title: {
    ...typography.h1,
    marginTop: spacing.md,
  },
  subtitle: {
    ...typography.bodySmall,
    color: colors.bark,
  },
  form: {
    gap: spacing.md,
  },
  input: {
    ...typography.body,
    backgroundColor: colors.white,
    borderWidth: 1,
    borderColor: colors.sand,
    borderRadius: radii.default,
    paddingHorizontal: spacing.md,
    paddingVertical: 14,
    color: colors.night,
  },
  error: {
    ...typography.bodySmall,
    color: colors.warmthDeep,
  },
  serverBlock: {
    marginTop: spacing.xl,
    gap: spacing.xs,
    alignItems: 'center',
  },
  serverLabel: {
    ...typography.caption,
  },
  serverInput: {
    ...typography.bodySmall,
    width: '100%',
    backgroundColor: colors.white,
    borderWidth: 1,
    borderColor: colors.sand,
    borderRadius: radii.default,
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
    color: colors.night,
  },
});
