import type { Metadata, Viewport } from 'next';
import localFont from 'next/font/local';
import type { ReactNode } from 'react';
import { AppProviders } from '@/providers/app-providers';
import './globals.css';

const geist = localFont({
  src: './fonts/Geist.woff2',
  weight: '100 900',
  variable: '--font-geist-sans',
  display: 'swap',
});

const mono = localFont({
  src: './fonts/GeistMono.woff2',
  weight: '100 900',
  variable: '--font-geist-mono',
  display: 'swap',
  preload: false,
});

export const metadata: Metadata = {
  title: 'TenderPilot',
  description: 'An AI-powered platform for government tender discovery and procurement assistance.',
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  interactiveWidget: 'resizes-content',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={geist.variable + ' ' + mono.variable} suppressHydrationWarning>
      <body className="min-h-dvh">
        <AppProviders>
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-card focus:p-3"
          >
            Skip to content
          </a>
          {children}
        </AppProviders>
      </body>
    </html>
  );
}
