import Image from 'next/image';
import { cn } from '@/lib/utils';

type BrandLogoProps = {
  size?: number;
  iconOnly?: boolean;
  wordmark?: boolean;
  theme?: 'auto' | 'light' | 'dark';
  className?: string;
};

export function BrandLogo({
  size = 36,
  iconOnly = false,
  wordmark = !iconOnly,
  theme = 'auto',
  className,
}: BrandLogoProps) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center gap-2.5 font-semibold tracking-tight',
        theme === 'dark' && 'text-[#F8FAFC]',
        theme === 'light' && 'text-[#0B1120]',
        className,
      )}
    >
      <Image
        src="/brand/logo-mark.svg"
        width={size}
        height={size}
        alt={wordmark ? '' : 'TenderPilot'}
        unoptimized
      />
      {wordmark && <span>TenderPilot</span>}
    </span>
  );
}

export function AssistantMark({ size = 24 }: { size?: number }) {
  return <Image src="/brand/assistant-icon.svg" width={size} height={size} alt="" unoptimized />;
}
