import React from 'react';
import { NavigationContainer, DefaultTheme } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { RootStackParamList } from './types';
import { Login } from '../screens/Login';
import { Chat } from '../screens/Chat';
import { Settings } from '../screens/Settings';
import { colors } from '../../design/colors';
import { fontFamily } from '../../design/typography';
import { useAuthStore } from '../../state/authStore';

const Stack = createNativeStackNavigator<RootStackParamList>();

const navTheme = {
  ...DefaultTheme,
  colors: {
    ...DefaultTheme.colors,
    background: colors.cream,
    card: colors.cream,
    text: colors.night,
    border: colors.sand,
    primary: colors.warmth,
    notification: colors.warmth,
  },
  fonts: DefaultTheme.fonts,
};

export const RootNavigator: React.FC = () => {
  const signedIn = useAuthStore((s) => s.status === 'signedIn' && !!s.token);

  return (
    <NavigationContainer theme={navTheme}>
      <Stack.Navigator
        screenOptions={{
          headerStyle: { backgroundColor: colors.cream },
          headerTitleStyle: { fontFamily: fontFamily.display, color: colors.night },
          headerTintColor: colors.warmth,
          headerShadowVisible: false,
          contentStyle: { backgroundColor: colors.cream },
        }}
      >
        {!signedIn ? (
          <Stack.Screen name="Login" component={Login} options={{ headerShown: false }} />
        ) : (
          <>
            <Stack.Screen name="Chat" component={Chat} options={{ headerShown: false }} />
            <Stack.Screen
              name="Settings"
              component={Settings}
              options={{ title: 'Settings', presentation: 'modal' }}
            />
          </>
        )}
      </Stack.Navigator>
    </NavigationContainer>
  );
};
