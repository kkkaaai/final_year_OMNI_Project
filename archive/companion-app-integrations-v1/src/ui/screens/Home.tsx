import React from 'react';
import { View, Text, StyleSheet, ScrollView, Pressable } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../navigation/types';
import { Card, Label, Tag, Divider, Button, PebbleMark } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { useDeviceStore } from '../../state/deviceStore';
import { useIntegrationStore } from '../../state/integrationStore';
import { useActivityStore, ActivityEntry } from '../../state/activityStore';
import { useSettingsStore } from '../../state/settingsStore';
import { findIntegration } from '../../integrations/registry';
import { getMockTransport } from '../../bootstrap';

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>;

export const HomeScreen: React.FC<Props> = ({ navigation }) => {
  const status = useDeviceStore((s) => s.status);
  const device = useDeviceStore((s) => s.device);
  const firmware = useDeviceStore((s) => s.firmware);
  const battery = useDeviceStore((s) => s.battery);
  const activeId = useIntegrationStore((s) => s.activeId);
  const entries = useActivityStore((s) => s.entries);
  const active = findIntegration(activeId);
  const transportMode = useSettingsStore((s) => s.transportMode);
  const showSimulate = transportMode === 'mock';

  const onSimulate = () => {
    const mock = getMockTransport();
    if (mock) void mock.simulatePress();
  };

  return (
    <View style={styles.root}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.header}>
          <Label>Your pebble</Label>
          <Text style={typography.h2}>{statusHeadline(status)}</Text>
        </View>

        <Card>
          <View style={styles.deviceRow}>
            <PebbleMark size={48} />
            <View style={styles.deviceInfo}>
              <Text style={typography.h4}>{device ?? 'No device paired'}</Text>
              <Text style={typography.bodySmall}>{deviceSubtitle(firmware, battery)}</Text>
            </View>
          </View>
        </Card>

        <View style={styles.divider}>
          <Divider />
        </View>

        <Label>Active integration</Label>
        {active ? (
          <Card accent onPress={() => navigation.navigate('Integrations')}>
            <Tag>{active.manifest.name}</Tag>
            <Text style={[typography.h3, styles.activeTitle]}>{active.manifest.description}</Text>
            <Text style={typography.bodySmall}>
              {active.isReady() ? 'Ready to receive your next press.' : 'Needs configuration.'}
            </Text>
          </Card>
        ) : (
          <Card onPress={() => navigation.navigate('Integrations')}>
            <Text style={typography.body}>No integration active. Tap to choose one.</Text>
          </Card>
        )}

        <Label>Recent</Label>
        {entries.length === 0 ? (
          <Card>
            <Text style={typography.body}>
              Nothing yet. Press the pebble — or tap Simulate press below — and you'll see your
              voice land here.
            </Text>
          </Card>
        ) : (
          entries.slice(0, 6).map((e) => <ActivityCard key={e.id} entry={e} />)
        )}

        <View style={styles.actions}>
          <Button
            label="Manage integrations"
            variant="secondary"
            onPress={() => navigation.navigate('Integrations')}
          />
          <Button
            label="Settings"
            variant="ghost"
            onPress={() => navigation.navigate('Settings')}
          />
        </View>

        <View style={styles.footSpacer} />
      </ScrollView>

      {showSimulate && (
        <Pressable
          onPress={onSimulate}
          style={({ pressed }) => [styles.fab, pressed && styles.fabPressed]}
        >
          <Text style={styles.fabText}>Simulate press</Text>
        </Pressable>
      )}
    </View>
  );
};

const ActivityCard: React.FC<{ entry: ActivityEntry }> = ({ entry }) => (
  <Card>
    <Text style={typography.caption}>{relativeTime(entry.timestamp)}</Text>
    <Text style={typography.body}>"{entry.transcript}"</Text>
    <Text style={[typography.bodySmall, styles.routed]}>{summarizeRouting(entry)}</Text>
  </Card>
);

function statusHeadline(status: string): string {
  switch (status) {
    case 'connected':
      return 'Connected.';
    case 'connecting':
      return 'Connecting…';
    default:
      return 'Not paired.';
  }
}

function deviceSubtitle(fw: string | null, battery: number | null): string {
  const parts: string[] = [];
  if (battery != null) parts.push(`Battery ${battery}%`);
  if (fw) parts.push(`Firmware ${fw}`);
  if (parts.length === 0) return 'Waiting for device';
  return parts.join(' · ');
}

function summarizeRouting(e: ActivityEntry): string {
  const target = e.integrationName ?? 'No integration';
  const memory = e.memoryWritten ? 'Saved to OMNI-Memory' : 'Memory write failed';
  const status = e.success
    ? e.userMessage ?? `Sent to ${target}`
    : e.error ?? `Failed at ${target}`;
  return `${status} · ${memory}`;
}

function relativeTime(ts: number): string {
  const delta = Math.max(0, Date.now() - ts);
  if (delta < 60_000) return 'just now';
  const mins = Math.round(delta / 60_000);
  if (mins < 60) return `${mins} minute${mins === 1 ? '' : 's'} ago`;
  const hrs = Math.round(mins / 60);
  return `${hrs} hour${hrs === 1 ? '' : 's'} ago`;
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.cream,
  },
  content: {
    padding: spacing.lg,
    gap: spacing.md,
  },
  header: {
    gap: spacing.xs,
    marginBottom: spacing.sm,
  },
  deviceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },
  deviceInfo: {
    flex: 1,
  },
  divider: {
    marginVertical: spacing.md,
  },
  activeTitle: {
    marginTop: spacing.sm,
    marginBottom: spacing.xs,
  },
  routed: {
    marginTop: spacing.sm,
    color: colors.stone,
  },
  actions: {
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  footSpacer: {
    height: 96,
  },
  fab: {
    position: 'absolute',
    bottom: spacing.lg,
    left: spacing.lg,
    right: spacing.lg,
    backgroundColor: colors.warmth,
    borderRadius: 9999,
    paddingVertical: 18,
    alignItems: 'center',
    shadowColor: colors.warmth,
    shadowOpacity: 0.3,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 6 },
    elevation: 6,
  },
  fabPressed: {
    backgroundColor: colors.warmthDeep,
  },
  fabText: {
    ...typography.button,
    color: colors.white,
  },
});
