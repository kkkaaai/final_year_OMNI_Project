import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import type { StateStorage } from 'zustand/middleware';

/**
 * zustand-compatible storage that picks the best backend per platform:
 * SecureStore on iOS/Android (Keychain / Keystore), localStorage on web.
 *
 * Both are key-value string stores, which is all zustand/middleware/persist
 * needs (values are JSON-stringified by createJSONStorage).
 */

const webStorage: StateStorage = {
  getItem: (name) => {
    try {
      return typeof localStorage !== 'undefined' ? localStorage.getItem(name) : null;
    } catch {
      return null;
    }
  },
  setItem: (name, value) => {
    try {
      if (typeof localStorage !== 'undefined') localStorage.setItem(name, value);
    } catch {
      // quota / privacy mode — silently drop
    }
  },
  removeItem: (name) => {
    try {
      if (typeof localStorage !== 'undefined') localStorage.removeItem(name);
    } catch {
      // noop
    }
  },
};

const nativeStorage: StateStorage = {
  getItem: async (name) => {
    try {
      return await SecureStore.getItemAsync(name);
    } catch {
      return null;
    }
  },
  setItem: async (name, value) => {
    try {
      await SecureStore.setItemAsync(name, value);
    } catch {
      // ignore — persist will try again next write
    }
  },
  removeItem: async (name) => {
    try {
      await SecureStore.deleteItemAsync(name);
    } catch {
      // noop
    }
  },
};

export const storage: StateStorage = Platform.OS === 'web' ? webStorage : nativeStorage;
