import React from 'react';
import { View, Text, StyleSheet, ViewStyle } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { typography } from '../../design/typography';

interface TagProps {
  children: string;
  style?: ViewStyle;
}

export const Tag: React.FC<TagProps> = ({ children, style }) => (
  <View style={[styles.tag, style]}>
    <Text style={typography.tag}>{children}</Text>
  </View>
);

const styles = StyleSheet.create({
  tag: {
    alignSelf: 'flex-start',
    backgroundColor: colors.warmthGlow,
    paddingVertical: 4,
    paddingHorizontal: 12,
    borderRadius: radii.sm,
  },
});
