import Link from 'next/link';
import { ClipboardCheck, Files, Search } from 'lucide-react';
import { AssistantMark, BrandLogo } from '@/components/ui/brand-logo';
import type { ReactNode } from 'react';

const capabilities = [
  [Search, 'Intelligent Tender Discovery', 'Find public notices by buyer, category and deadline.'],
  [Files, 'AI-Powered Document Analysis', 'Read eligibility clauses with citations to the source.'],
  [ClipboardCheck, 'Personalized Bid Preparation', 'Track documents, deadlines and bid readiness.'],
] as const;

export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <main id="main-content" className="auth-shell">
      <section className="auth-brand">
        <div className="auth-mesh" aria-hidden="true" />
        <div className="auth-brand-content">
          <Link href="/about" className="auth-logo">
            <BrandLogo size={42} theme="dark" />
          </Link>
          <div className="auth-brand-copy">
            <div className="auth-sparkle">
              <AssistantMark size={32} />
            </div>
            <p className="auth-tagline">Your next government opportunity starts here.</p>
            <p className="auth-description">
              Discover relevant tenders, understand complex requirements and prepare winning
              strategies with evidence-backed AI.
            </p>
          </div>
          <ul className="auth-capabilities">
            {capabilities.map(([Icon, title, detail]) => (
              <li key={title}>
                <span>
                  <Icon size={18} aria-hidden="true" />
                </span>
                <div>
                  <p>{title}</p>
                  <small>{detail}</small>
                </div>
              </li>
            ))}
          </ul>
          <Link href="/tenders" className="auth-catalog-link">
            Explore the public tender catalog
          </Link>
        </div>
      </section>
      <div className="auth-workspace">{children}</div>
    </main>
  );
}
