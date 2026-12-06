import { BrandLogo } from './brand-logo';

export function LoadingState({ label }: { label: string }) {
  return (
    <p className="flex items-center gap-2 font-medium" role="status">
      <span aria-hidden="true" className="motion-safe:animate-pulse">
        <BrandLogo size={22} iconOnly />
      </span>
      {label}
    </p>
  );
}
