import React from 'react';
import Svg, { Path } from 'react-native-svg';
import { colors } from '../../design/colors';

interface PebbleMarkProps {
  size?: number;
  color?: string;
}

export const PebbleMark: React.FC<PebbleMarkProps> = ({
  size = 64,
  color = colors.warmth,
}) => {
  const width = size;
  const height = Math.round(size * (58 / 64));
  return (
    <Svg width={width} height={height} viewBox="0 0 64 58" fill="none">
      <Path
        d="M32 6C18 5 7 15 8 30C9 44 19 52 32 52C45 52 55 43 56 30C57 17 46 7 32 6Z"
        fill={color}
        fillOpacity={0.15}
        stroke={color}
        strokeWidth={2}
      />
      <Path
        d="M22 22C23 21 24 22 23 23"
        stroke={color}
        strokeWidth={1.2}
        strokeLinecap="round"
        opacity={0.5}
      />
      <Path
        d="M20 25C21 24.5 21.5 25.5 20.5 25.8"
        stroke={color}
        strokeWidth={1}
        strokeLinecap="round"
        opacity={0.4}
      />
    </Svg>
  );
};
