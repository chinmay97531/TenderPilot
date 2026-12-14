import { LoaderCircle, type LucideIcon } from 'lucide-react';
import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

type Variant = 'secondary' | 'primary' | 'glass' | 'outline' | 'ghost' | 'danger';
type Size = 'small' | 'default' | 'large';

const variants: Record<Variant, string> = {
  secondary: 'border-border bg-card text-foreground hover:bg-muted',
  primary: 'border-transparent primary-action text-primary-foreground hover:brightness-105',
  glass: 'border-border bg-card/70 text-foreground hover:bg-muted',
  outline: 'border-border bg-transparent text-foreground hover:bg-muted',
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

type ButtonProps = ComponentProps<'button'> & {
  variant?: Variant;
  size?: Size;
  leadingIcon?: LucideIcon;
  trailingIcon?: LucideIcon;
  loading?: boolean;
} & ({ iconOnly: true; 'aria-label': string; title: string } | { iconOnly?: false });

const iconSizes = { small: 14, default: 17, large: 20 };

export function Button({
  className,
  variant = 'secondary',
  size = 'default',
  type = 'button',
  leadingIcon: Leading,
  trailingIcon: Trailing,
  iconOnly,
  loading,
  disabled,
  children,
  ...props
}: ButtonProps) {
  const dimension = iconSizes[size];
  return (
    <button
      {...props}
      type={type}
      className={buttonClass(
        variant,
        cn(size === 'large' && 'min-h-12', iconOnly && 'min-w-11 px-0', className),
      )}
      disabled={disabled || loading}
      aria-busy={loading || props['aria-busy']}
    >
      {loading ? (
        <LoaderCircle
          size={dimension}
          aria-hidden="true"
          className="shrink-0 motion-safe:animate-spin"
        />
      ) : (
        Leading && (
          <Leading size={dimension} strokeWidth={1.8} aria-hidden="true" className="shrink-0" />
        )
      )}
      {children}
      {Trailing && (
        <Trailing size={dimension} strokeWidth={1.8} aria-hidden="true" className="shrink-0" />
      )}
    </button>
  );
}
