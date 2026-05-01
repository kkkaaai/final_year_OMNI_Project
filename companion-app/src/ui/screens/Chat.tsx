import React, { useEffect, useRef, useState } from 'react';
import {
  FlatList,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useNavigation } from '@react-navigation/native';
import type { NativeStackNavigationProp } from '@react-navigation/native-stack';
import { colors } from '../../design/colors';
import { spacing } from '../../design/spacing';
import { typography } from '../../design/typography';
import { radii } from '../../design/radii';
import { useChatStore } from '../../state/chatStore';
import type { Message } from '../../api/messages';
import type { RootStackParamList } from '../navigation/types';

type Nav = NativeStackNavigationProp<RootStackParamList, 'Chat'>;

export const Chat: React.FC = () => {
  const navigation = useNavigation<Nav>();
  const messages = useChatStore((s) => s.messages);
  const socketStatus = useChatStore((s) => s.socketStatus);
  const listening = useChatStore((s) => s.listening);
  const loadHistory = useChatStore((s) => s.loadHistory);
  const connect = useChatStore((s) => s.connect);
  const disconnect = useChatStore((s) => s.disconnect);
  const sendMessage = useChatStore((s) => s.sendMessage);

  const [draft, setDraft] = useState('');
  const listRef = useRef<FlatList<Message>>(null);

  useEffect(() => {
    void loadHistory();
    connect();
    return () => disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (messages.length === 0) return;
    const t = setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 30);
    return () => clearTimeout(t);
  }, [messages.length]);

  const onSend = () => {
    const trimmed = draft.trim();
    if (!trimmed) return;
    sendMessage(trimmed);
    setDraft('');
  };

  return (
    <SafeAreaView style={styles.safe} edges={['top', 'bottom']}>
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>omni</Text>
          <Text style={[styles.status, listening && styles.statusListening]}>
            {listening ? 'listening…' : statusLabel(socketStatus)}
          </Text>
        </View>
        <Pressable onPress={() => navigation.navigate('Settings')} hitSlop={12}>
          <Text style={styles.settingsLink}>settings</Text>
        </Pressable>
      </View>

      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        keyboardVerticalOffset={Platform.OS === 'ios' ? 0 : 0}
        style={styles.flex}
      >
        <FlatList
          ref={listRef}
          data={messages}
          keyExtractor={(m) => m.id}
          contentContainerStyle={styles.listContent}
          renderItem={({ item }) => <Bubble message={item} />}
          ListEmptyComponent={<EmptyState />}
          onContentSizeChange={() => listRef.current?.scrollToEnd({ animated: false })}
        />

        <View style={styles.composer}>
          <TextInput
            style={styles.input}
            placeholder="message omni"
            placeholderTextColor={colors.stone}
            value={draft}
            onChangeText={setDraft}
            multiline
            onSubmitEditing={onSend}
            returnKeyType="send"
            blurOnSubmit
          />
          <Pressable
            onPress={onSend}
            disabled={!draft.trim()}
            style={({ pressed }) => [
              styles.sendButton,
              !draft.trim() && styles.sendButtonDisabled,
              pressed && styles.sendButtonPressed,
            ]}
          >
            <Text style={styles.sendLabel}>send</Text>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
};

const Bubble: React.FC<{ message: Message }> = ({ message }) => {
  const isUser = message.role === 'user';
  return (
    <View style={[styles.bubbleRow, isUser ? styles.bubbleRowUser : styles.bubbleRowAssistant]}>
      <View style={[styles.bubble, isUser ? styles.bubbleUser : styles.bubbleAssistant]}>
        <Text style={[styles.bubbleText, isUser ? styles.bubbleTextUser : styles.bubbleTextAssistant]}>
          {message.content}
        </Text>
      </View>
    </View>
  );
};

const EmptyState: React.FC = () => (
  <View style={styles.empty}>
    <Text style={styles.emptyTitle}>say hello</Text>
    <Text style={styles.emptyBody}>
      this is where you and your agent talk. in S1 it's an echo — press send and the same text comes back.
    </Text>
  </View>
);

function statusLabel(status: string): string {
  switch (status) {
    case 'connecting':
      return 'connecting…';
    case 'open':
      return 'connected';
    case 'closed':
      return 'reconnecting…';
    default:
      return 'offline';
  }
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.cream },
  flex: { flex: 1 },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.sand,
    backgroundColor: colors.cream,
  },
  title: {
    ...typography.h3,
  },
  status: {
    ...typography.caption,
    marginTop: 2,
  },
  statusListening: {
    color: colors.warmth,
    fontWeight: '600',
  },
  settingsLink: {
    ...typography.label,
  },
  listContent: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    gap: spacing.sm,
    flexGrow: 1,
  },
  bubbleRow: {
    flexDirection: 'row',
    paddingVertical: spacing.xs,
  },
  bubbleRowUser: { justifyContent: 'flex-end' },
  bubbleRowAssistant: { justifyContent: 'flex-start' },
  bubble: {
    maxWidth: '82%',
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm + 2,
    borderRadius: radii.default,
  },
  bubbleUser: {
    backgroundColor: colors.warmth,
    borderBottomRightRadius: 6,
  },
  bubbleAssistant: {
    backgroundColor: colors.white,
    borderWidth: 1,
    borderColor: colors.sand,
    borderBottomLeftRadius: 6,
  },
  bubbleText: {
    ...typography.body,
  },
  bubbleTextUser: { color: colors.white },
  bubbleTextAssistant: { color: colors.night },
  empty: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.lg,
    gap: spacing.sm,
  },
  emptyTitle: {
    ...typography.h3,
  },
  emptyBody: {
    ...typography.bodySmall,
    textAlign: 'center',
  },
  composer: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.sand,
    backgroundColor: colors.cream,
  },
  input: {
    ...typography.body,
    flex: 1,
    minHeight: 44,
    maxHeight: 140,
    backgroundColor: colors.white,
    borderWidth: 1,
    borderColor: colors.sand,
    borderRadius: radii.default,
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
    color: colors.night,
  },
  sendButton: {
    paddingHorizontal: spacing.md,
    paddingVertical: 10,
    backgroundColor: colors.warmth,
    borderRadius: radii.default,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendButtonPressed: {
    backgroundColor: colors.warmthDeep,
  },
  sendButtonDisabled: {
    opacity: 0.4,
  },
  sendLabel: {
    ...typography.button,
    color: colors.white,
  },
});
