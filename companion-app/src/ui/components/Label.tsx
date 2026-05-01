import React from 'react';
import { Text, TextStyle } from 'react-native';
import { typography } from '../../design/typography';

interface LabelProps {
  children: string;
  style?: TextStyle;
}

export const Label: React.FC<LabelProps> = ({ children, style }) => (
  <Text style={[typography.label, style]}>{children}</Text>
);
