import React from 'react';
import { View, Text, StyleSheet, SafeAreaView } from 'react-native';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../navigation/types';
import { Button, Label, PebbleMark } from '../components';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';

type Props = NativeStackScreenProps<RootStackParamList, 'Onboarding'>;

export const OnboardingScreen: React.FC<Props> = ({ navigation }) => (
  <SafeAreaView style={styles.safe}>
    <View style={styles.container}>
      <View style={styles.mark}>
        <PebbleMark size={96} />
      </View>

      <Label>Welcome</Label>
      <Text style={styles.h1}>A quiet button for a loud world.</Text>
      <Text style={styles.body}>
        Plug in your pebble. Pair it with this app. Your voice goes where you want it — email,
        calendar, memory, anything.
      </Text>

      <View style={styles.actions}>
        <Button label="Pair pebble" onPress={() => navigation.replace('Home')} />
        <Button
          label="Skip for now"
          variant="ghost"
          onPress={() => navigation.replace('Home')}
        />
      </View>
    </View>
  </SafeAreaView>
);

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: colors.cream,
  },
  container: {
    flex: 1,
    paddingHorizontal: spacing.lg,
    justifyContent: 'center',
    gap: spacing.md,
  },
  mark: {
    alignItems: 'center',
    marginBottom: spacing.xl,
  },
  h1: {
    ...typography.h1,
    fontSize: 36,
    lineHeight: 40,
  },
  body: {
    ...typography.body,
  },
  actions: {
    gap: spacing.sm,
    marginTop: spacing.xl,
  },
});
