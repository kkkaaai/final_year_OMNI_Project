import React, { ReactNode } from 'react';
import { View, StyleSheet, ViewStyle, Pressable, GestureResponderEvent } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { spacing } from '../../design/spacing';
import { shadows } from '../../design/shadows';

interface CardProps {
  children: ReactNode;
  onPress?: (e: GestureResponderEvent) => void;
  accent?: boolean;
  style?: ViewStyle;
}

export const Card: React.FC<CardProps> = ({ children, onPress, accent = false, style }) => {
  const content = (pressed: boolean) => (
    <View style={[styles.card, pressed && shadows.hover, style]}>
      {children}
      {accent && <View style={styles.accentLine} />}
    </View>
  );

  if (onPress) {
    return <Pressable onPress={onPress}>{({ pressed }) => content(pressed)}</Pressable>;
  }
  return content(false);
};

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.white,
    borderColor: colors.sand,
    borderWidth: 1,
    borderRadius: radii.xl,
    padding: spacing.lg + spacing.sm,
    overflow: 'hidden',
    position: 'relative',
  },
  accentLine: {
    position: 'absolute',
    bottom: 0,
    left: 0,
    right: 0,
    height: 3,
    backgroundColor: colors.warmth,
  },
});
