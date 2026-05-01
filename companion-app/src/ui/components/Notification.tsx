import React, { ReactNode } from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';

interface NotificationProps {
  title: string;
  body?: string;
  icon?: ReactNode;
}

export const Notification: React.FC<NotificationProps> = ({ title, body, icon }) => (
  <View style={styles.container}>
    {icon && <View style={styles.iconBox}>{icon}</View>}
    <View style={styles.text}>
      <Text style={styles.title}>{title}</Text>
      {body && <Text style={styles.body}>{body}</Text>}
    </View>
  </View>
);

const styles = StyleSheet.create({
  container: {
    backgroundColor: colors.white,
    borderColor: colors.sand,
    borderWidth: 1,
    borderLeftColor: colors.warmth,
    borderLeftWidth: 3,
    borderTopRightRadius: radii.default,
    borderBottomRightRadius: radii.default,
    padding: spacing.md,
    flexDirection: 'row',
    gap: 12,
    alignItems: 'flex-start',
  },
  iconBox: {
    width: 32,
    height: 32,
    backgroundColor: colors.warmthGlow,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: {
    flex: 1,
  },
  title: {
    ...typography.body,
    fontWeight: '600',
    color: colors.night,
  },
  body: {
    ...typography.bodySmall,
    marginTop: 2,
  },
});
