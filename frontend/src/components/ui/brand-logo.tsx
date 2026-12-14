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
        'inline-flex shrink-0 items-center gap-2 font-bold tracking-tight',
        theme === 'auto' && 'text-[#0D2945] dark:text-[#F8FAFC]',
        theme === 'dark' && 'text-[#F8FAFC]',
        theme === 'light' && 'text-[#0B1120]',
        className,
      )}
    >
      <Image
        src="/brand/logo-mark.svg"
        width={size}
        height={size}
        alt={wordmark ? '' : 'TenderPilot India'}
        unoptimized
      />
      {wordmark && (
        <span className="flex flex-col items-center leading-none">
          TenderPilot
          <span
            className={cn(
              'mt-0.5 text-[0.58em] tracking-[0.2em]',
              theme === 'dark'
                ? 'text-[#ff975f]'
                : theme === 'light'
                  ? 'text-[#b53e00]'
                  : 'text-[#b53e00] dark:text-[#ff975f]',
            )}
          >
            INDIA
          </span>
        </span>
      )}
    </span>
  );
}

export function AssistantMark({ size = 24 }: { size?: number }) {
  return <Image src="/brand/assistant-icon.svg" width={size} height={size} alt="" unoptimized />;
}
