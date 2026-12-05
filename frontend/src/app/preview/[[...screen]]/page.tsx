import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { connection } from 'next/server';
import { PreviewContent } from '@/features/preview/preview-content';
import { screens, type PreviewScreen } from '@/features/preview/preview-routes';
import { PreviewShell } from '@/features/preview/preview-shell';

export const metadata: Metadata = {
  title: 'Prototype gallery | TenderPilot',
  robots: { index: false, follow: false },
};

export default async function Preview({ params }: PageProps<'/preview/[[...screen]]'>) {
  await connection();
  if (process.env.NODE_ENV !== 'development' || process.env.ENABLE_UI_PREVIEWS !== '1') notFound();
  const segments = (await params).screen ?? [];
  const key = segments[0] ?? 'overview';
  if (segments.length > 1 || !Object.hasOwn(screens, key)) notFound();
  const screen = key as PreviewScreen;

  return (
    <PreviewShell current={screen}>
      <h1 className="mb-5 text-3xl font-semibold tracking-tight">{screens[screen].label}</h1>
      <PreviewContent screen={screen} />
    </PreviewShell>
  );
}
