import React from 'react';
import { View, Text, StyleSheet, ScrollView } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../navigation/types';
import { Card, Label, Tag } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { allIntegrations } from '../../integrations/registry';
import { useIntegrationStore } from '../../state/integrationStore';

type Props = NativeStackScreenProps<RootStackParamList, 'Integrations'>;

export const IntegrationsScreen: React.FC<Props> = ({ navigation }) => {
  const activeId = useIntegrationStore((s) => s.activeId);
  const installedIds = useIntegrationStore((s) => s.installedIds);
  const all = allIntegrations();
  const installed = all.filter((i) => installedIds.includes(i.manifest.id));
  const available = all.filter((i) => !installedIds.includes(i.manifest.id));

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <Label>Installed</Label>
      {installed.length === 0 ? (
        <Card>
          <Text style={typography.body}>No integrations yet.</Text>
        </Card>
      ) : (
        installed.map((i) => {
          const isActive = i.manifest.id === activeId;
          return (
            <Card
              key={i.manifest.id}
              accent={isActive}
              onPress={() =>
                navigation.navigate('IntegrationDetail', { integrationId: i.manifest.id })
              }
            >
              <View style={styles.row}>
                <Text style={typography.h4}>{i.manifest.name}</Text>
                {isActive && <Tag>Active</Tag>}
              </View>
              <Text style={[typography.bodySmall, styles.desc]}>{i.manifest.description}</Text>
            </Card>
          );
        })
      )}

      {available.length > 0 && (
        <>
          <View style={styles.spacer} />
          <Label>Available</Label>
          {available.map((i) => (
            <Card
              key={i.manifest.id}
              onPress={() =>
                navigation.navigate('IntegrationDetail', { integrationId: i.manifest.id })
              }
            >
              <Text style={typography.h4}>{i.manifest.name}</Text>
              <Text style={[typography.bodySmall, styles.desc]}>{i.manifest.description}</Text>
            </Card>
          ))}
        </>
      )}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  scroll: {
    flex: 1,
    backgroundColor: colors.cream,
  },
  content: {
    padding: spacing.lg,
    gap: spacing.sm,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  desc: {
    marginTop: spacing.xs,
  },
  spacer: {
    height: spacing.md,
  },
});
