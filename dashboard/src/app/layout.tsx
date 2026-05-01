import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'omni dashboard',
  description: 'Connect services and mint API tokens for your OMNI agent.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
