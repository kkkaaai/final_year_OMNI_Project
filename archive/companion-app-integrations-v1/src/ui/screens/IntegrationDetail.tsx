import React from 'react';
import { View, Text, StyleSheet, ScrollView } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../navigation/types';
import { Card, Label, Button, Tag } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { findIntegration } from '../../integrations/registry';
import { useIntegrationStore } from '../../state/integrationStore';

type Props = NativeStackScreenProps<RootStackParamList, 'IntegrationDetail'>;

export const IntegrationDetailScreen: React.FC<Props> = ({ route, navigation }) => {
  const { integrationId } = route.params;
  const integration = findIntegration(integrationId);
  const activeId = useIntegrationStore((s) => s.activeId);
  const installedIds = useIntegrationStore((s) => s.installedIds);
  const setActive = useIntegrationStore((s) => s.setActive);
  const install = useIntegrationStore((s) => s.install);
  const uninstall = useIntegrationStore((s) => s.uninstall);

  if (!integration) {
    return (
      <View style={[styles.scroll, styles.center]}>
        <Text style={typography.body}>Unknown integration: {integrationId}</Text>
      </View>
    );
  }

  const isInstalled = installedIds.includes(integration.manifest.id);
  const isActive = activeId === integration.manifest.id;

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <View style={styles.header}>
        <Label>Integration</Label>
        <Text style={typography.h2}>{integration.manifest.name}</Text>
        <Text style={[typography.body, styles.desc]}>{integration.manifest.description}</Text>
        {isActive && <Tag>Active</Tag>}
      </View>

      {isInstalled ? (
        <Card>{integration.renderConfigScreen()}</Card>
      ) : (
        <Card>
          <Text style={typography.body}>
            Install this integration to configure it. Installation is local — nothing is shared
            until you set it active.
          </Text>
        </Card>
      )}

      <View style={styles.actions}>
        {!isInstalled && (
          <Button label="Install" onPress={() => install(integration.manifest.id)} />
        )}
        {isInstalled && !isActive && (
          <Button label="Set active" onPress={() => setActive(integration.manifest.id)} />
        )}
        {isActive && (
          <Button
            label="Deactivate"
            variant="secondary"
            onPress={() => setActive(null)}
          />
        )}
        {isInstalled && (
          <Button
            label="Uninstall"
            variant="ghost"
            onPress={() => {
              uninstall(integration.manifest.id);
              navigation.goBack();
            }}
          />
        )}
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  scroll: {
    flex: 1,
    backgroundColor: colors.cream,
  },
  center: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  content: {
    padding: spacing.lg,
    gap: spacing.md,
  },
  header: {
    gap: spacing.xs,
  },
  desc: {
    marginTop: spacing.xs,
  },
  actions: {
    gap: spacing.sm,
    marginTop: spacing.lg,
  },
});
