import React from 'react';
import { StyleSheet, ViewStyle } from 'react-native';
import Svg, { Defs, LinearGradient, Stop, Rect } from 'react-native-svg';
import { colors } from '../../design/colors';

interface DividerProps {
  width?: number;
  style?: ViewStyle;
}

export const Divider: React.FC<DividerProps> = ({ width = 800, style }) => (
  <Svg
    height={1}
    width={width}
    style={[styles.divider, style]}
  >
    <Defs>
      <LinearGradient id="dividerGrad" x1="0" y1="0" x2="1" y2="0">
        <Stop offset="0" stopColor={colors.sand} stopOpacity="0" />
        <Stop offset="0.5" stopColor={colors.sand} stopOpacity="1" />
        <Stop offset="1" stopColor={colors.sand} stopOpacity="0" />
      </LinearGradient>
    </Defs>
    <Rect x="0" y="0" width={width} height="1" fill="url(#dividerGrad)" />
  </Svg>
);

const styles = StyleSheet.create({
  divider: {
    alignSelf: 'center',
    maxWidth: '100%',
  },
});
