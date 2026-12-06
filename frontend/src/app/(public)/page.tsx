import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import { demoDisabled } from '@/lib/development-auth';

export default async function Home() {
  if (!demoDisabled()) redirect('/development');
  const jar = await cookies();
  redirect(jar.has('tp_access') || jar.has('tp_refresh') ? '/account/continue' : '/sign-in');
}
