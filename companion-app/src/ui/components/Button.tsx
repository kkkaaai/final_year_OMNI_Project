import React from 'react';
import { Pressable, Text, StyleSheet, ViewStyle, GestureResponderEvent } from 'react-native';
import { colors } from '../../design/colors';
import { radii } from '../../design/radii';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost';

interface ButtonProps {
  label: string;
  onPress?: (e: GestureResponderEvent) => void;
  variant?: ButtonVariant;
  disabled?: boolean;
  style?: ViewStyle;
}

export const Button: React.FC<ButtonProps> = ({
  label,
  onPress,
  variant = 'primary',
  disabled = false,
  style,
}) => {
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [
        styles.base,
        variantStyles[variant].container,
        pressed && variantStyles[variant].pressed,
        disabled && styles.disabled,
        style,
      ]}
    >
      {({ pressed }) => (
        <Text
          style={[
            styles.label,
            variantStyles[variant].label,
            pressed && variantStyles[variant].labelPressed,
          ]}
        >
          {label}
        </Text>
      )}
    </Pressable>
  );
};

const styles = StyleSheet.create({
  base: {
    paddingVertical: 14,
    paddingHorizontal: spacing.lg + spacing.sm,
    borderRadius: radii.default,
    alignItems: 'center',
    justifyContent: 'center',
  },
  label: {
    ...typography.button,
  },
  disabled: {
    opacity: 0.5,
  },
});

const variantStyles: Record<
  ButtonVariant,
  {
    container: ViewStyle;
    pressed: ViewStyle;
    label: { color: string };
    labelPressed: { color?: string };
  }
> = {
  primary: {
    container: {
      backgroundColor: colors.warmth,
    },
    pressed: {
      backgroundColor: colors.warmthDeep,
    },
    label: {
      color: colors.white,
    },
    labelPressed: {},
  },
  secondary: {
    container: {
      backgroundColor: 'transparent',
      borderWidth: 1.5,
      borderColor: colors.sand,
    },
    pressed: {
      borderColor: colors.warmth,
    },
    label: {
      color: colors.night,
    },
    labelPressed: {
      color: colors.warmth,
    },
  },
  ghost: {
    container: {
      backgroundColor: colors.creamMid,
    },
    pressed: {
      backgroundColor: colors.sand,
    },
    label: {
      color: colors.earth,
    },
    labelPressed: {},
  },
};
