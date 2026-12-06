import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

type Variant = 'secondary' | 'primary' | 'ghost' | 'danger';

const variants: Record<Variant, string> = {
  secondary: 'border-border bg-card text-foreground hover:bg-muted',
  primary: 'border-transparent bg-primary text-primary-foreground hover:brightness-105',
  ghost: 'border-transparent text-foreground hover:bg-muted',
  danger: 'border-transparent bg-destructive text-background hover:brightness-105',
};

export function buttonClass(variant: Variant = 'secondary', className?: string) {
  return cn(
    'inline-flex min-h-11 items-center justify-center gap-2 rounded-[var(--control-radius)] border px-4 text-center text-sm font-medium transition-[background-color,filter] duration-[var(--motion-fast)] disabled:opacity-55',
    variants[variant],
    className,
  );
}

export function Button({
  className,
  variant = 'secondary',
  type = 'button',
  ...props
}: ComponentProps<'button'> & { variant?: Variant }) {
  return <button type={type} className={buttonClass(variant, className)} {...props} />;
}
