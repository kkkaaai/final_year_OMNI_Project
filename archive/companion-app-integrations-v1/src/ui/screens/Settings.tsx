import React from 'react';
import { View, Text, StyleSheet, ScrollView, TextInput, Pressable } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../navigation/types';
import { Card, Label, Divider } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { radii } from '../../design/radii';
import {
  useSettingsStore,
  TransportMode,
  TranscriptionProvider,
} from '../../state/settingsStore';

type Props = NativeStackScreenProps<RootStackParamList, 'Settings'>;

const TRANSPORT_OPTIONS: { id: TransportMode; label: string; hint: string; disabled?: boolean }[] = [
  { id: 'mock', label: 'Mock', hint: 'Simulate presses in the app. No hardware needed.' },
  { id: 'ws', label: 'WebSocket (dev)', hint: 'Real pebble via the Mac bridge. See bridge-dev/.' },
  { id: 'ble', label: 'BLE', hint: 'Direct connection. Blocked on hardware power-delivery fix.', disabled: true },
];

const PROVIDER_OPTIONS: { id: TranscriptionProvider; label: string; hint: string }[] = [
  { id: 'mock', label: 'Mock', hint: 'Canned transcripts. Fastest feedback loop.' },
  { id: 'groq', label: 'Groq (whisper-large-v3-turbo)', hint: 'Real cloud transcription. ~100–300ms.' },
];

export const SettingsScreen: React.FC<Props> = () => {
  const transportMode = useSettingsStore((s) => s.transportMode);
  const setTransportMode = useSettingsStore((s) => s.setTransportMode);
  const wsUrl = useSettingsStore((s) => s.wsUrl);
  const setWsUrl = useSettingsStore((s) => s.setWsUrl);
  const transcriptionProvider = useSettingsStore((s) => s.transcriptionProvider);
  const setTranscriptionProvider = useSettingsStore((s) => s.setTranscriptionProvider);
  const groqApiKey = useSettingsStore((s) => s.groqApiKey);
  const setGroqApiKey = useSettingsStore((s) => s.setGroqApiKey);

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <Label>Transport</Label>
      <Card>
        <View style={styles.group}>
          {TRANSPORT_OPTIONS.map((opt) => (
            <OptionRow
              key={opt.id}
              label={opt.label}
              hint={opt.hint}
              selected={transportMode === opt.id}
              disabled={opt.disabled}
              onPress={() => !opt.disabled && setTransportMode(opt.id)}
            />
          ))}
        </View>

        {transportMode === 'ws' && (
          <View style={styles.fieldGroup}>
            <Label>Bridge URL</Label>
            <TextInput
              style={styles.input}
              value={wsUrl}
              onChangeText={setWsUrl}
              placeholder="ws://192.168.1.42:8765"
              placeholderTextColor={colors.stone}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
            />
            <Text style={typography.bodySmall}>
              Run `ws_bridge.py` on your Mac (see bridge-dev/README.md). Use your Mac's LAN IP —
              the phone can't reach `localhost` unless it's a simulator on the same machine.
            </Text>
          </View>
        )}
      </Card>

      <View style={styles.divider}>
        <Divider />
      </View>

      <Label>Transcription</Label>
      <Card>
        <View style={styles.group}>
          {PROVIDER_OPTIONS.map((opt) => (
            <OptionRow
              key={opt.id}
              label={opt.label}
              hint={opt.hint}
              selected={transcriptionProvider === opt.id}
              onPress={() => setTranscriptionProvider(opt.id)}
            />
          ))}
        </View>

        {transcriptionProvider === 'groq' && (
          <View style={styles.fieldGroup}>
            <Label>Groq API key</Label>
            <TextInput
              style={styles.input}
              value={groqApiKey}
              onChangeText={setGroqApiKey}
              placeholder="gsk_…"
              placeholderTextColor={colors.stone}
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
            />
            <Text style={typography.bodySmall}>
              Get a key at console.groq.com. In Phase 1 the key is kept in memory only — re-enter
              after app restart. Persistent secure storage comes in a later slice.
            </Text>
          </View>
        )}
      </Card>

      <View style={styles.divider}>
        <Divider />
      </View>

      <Label>Data</Label>
      <Card>
        <StaticRow label="Memory" value="OMNI-Memory (always on)" />
        <StaticRow label="History" value="Last 100 activity entries" />
      </Card>
    </ScrollView>
  );
};

interface OptionRowProps {
  label: string;
  hint: string;
  selected: boolean;
  disabled?: boolean;
  onPress: () => void;
}

const OptionRow: React.FC<OptionRowProps> = ({ label, hint, selected, disabled, onPress }) => (
  <Pressable
    onPress={onPress}
    disabled={disabled}
    style={({ pressed }) => [
      styles.option,
      selected && styles.optionSelected,
      disabled && styles.optionDisabled,
      pressed && !disabled && styles.optionPressed,
    ]}
  >
    <View style={styles.optionText}>
      <Text style={[typography.body, selected && styles.optionLabelSelected]}>{label}</Text>
      <Text style={typography.bodySmall}>{hint}</Text>
    </View>
    <View style={[styles.bullet, selected && styles.bulletSelected]} />
  </Pressable>
);

const StaticRow: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <View style={styles.staticRow}>
    <Text style={typography.bodySmall}>{label}</Text>
    <Text style={[typography.bodySmall, styles.staticValue]}>{value}</Text>
  </View>
);

const styles = StyleSheet.create({
  scroll: {
    flex: 1,
    backgroundColor: colors.cream,
  },
  content: {
    padding: spacing.lg,
    gap: spacing.sm,
  },
  group: {
    gap: spacing.sm,
  },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    padding: spacing.sm,
    borderRadius: radii.default,
    borderWidth: 1,
    borderColor: colors.sand,
  },
  optionSelected: {
    borderColor: colors.warmth,
    backgroundColor: colors.warmthGlow,
  },
  optionDisabled: {
    opacity: 0.5,
  },
  optionPressed: {
    borderColor: colors.warmthLight,
  },
  optionText: {
    flex: 1,
    gap: 2,
  },
  optionLabelSelected: {
    color: colors.warmthDeep,
    fontWeight: '600',
  },
  bullet: {
    width: 14,
    height: 14,
    borderRadius: 7,
    borderWidth: 1.5,
    borderColor: colors.sand,
  },
  bulletSelected: {
    backgroundColor: colors.warmth,
    borderColor: colors.warmth,
  },
  fieldGroup: {
    marginTop: spacing.md,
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
  divider: {
    marginVertical: spacing.md,
  },
  staticRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: spacing.sm,
  },
  staticValue: {
    color: colors.night,
    fontWeight: '500',
  },
});
