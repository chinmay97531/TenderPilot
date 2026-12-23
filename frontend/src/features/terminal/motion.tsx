'use client';
import Link from 'next/link';
import { ArrowRight, Sparkles } from 'lucide-react';
import { useEffect, useRef } from 'react';
import s from './terminal.module.css';

export function Magnetic({ children }: { children: string }) {
  return (
    <Link
      href="/judge"
      className={s.magnet}
      onPointerMove={(e) => {
        const el = e.currentTarget,
          b = el.getBoundingClientRect();
        el.style.setProperty('--dx', (e.clientX - b.x - b.width / 2) * 0.065 + 'px');
        el.style.setProperty('--dy', (e.clientY - b.y - b.height / 2) * 0.19 + 'px');
      }}
    >
      <span>
        <Sparkles aria-hidden size={18} />
        {children}
        <ArrowRight aria-hidden size={18} />
      </span>
    </Link>
  );
}
export function Waves() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current,
      hero = canvas?.parentElement;
    if (
      typeof IntersectionObserver === 'undefined' ||
      typeof matchMedia === 'undefined' ||
      !canvas ||
      !hero ||
      navigator.hardwareConcurrency < 4 ||
      ('connection' in navigator && (navigator.connection as { saveData?: boolean }).saveData)
    )
      return;
    const motion = matchMedia('(prefers-reduced-motion: no-preference) and (min-width: 800px)');
    let surface: ReturnType<typeof import('./liquid').mountLiquid>,
      visible = false,
      dead = false,
      loaded = false;
    function update() {
      if (!hero || !canvas || dead) return;
      const run =
        document.documentElement.dataset.motion !== 'reduce' &&
        visible &&
        motion.matches &&
        !document.hidden;
      hero.classList.toggle(s.running, run);
      if (run && !loaded) {
        loaded = true;
        void import('./liquid')
          .then(({ mountLiquid }) => {
            if (!dead) {
              surface = mountLiquid(canvas);
              update();
            }
          })
          .catch(() => {});
      }
      surface?.active(run);
    }
    const obs = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      update();
    });
    function move(e: PointerEvent) {
      if (!hero || !motion.matches || !visible) return;
      const b = hero.getBoundingClientRect(),
        x = (e.clientX - b.left) / b.width,
        y = (e.clientY - b.top) / b.height;
      hero.style.setProperty('--tilt', (x - 0.5) * 18 + 'px');
      surface?.move(x, y);
    }
    const preferences = new MutationObserver(update);
    preferences.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-motion'],
    });
    obs.observe(hero);
    motion.addEventListener('change', update);
    document.addEventListener('visibilitychange', update);
    hero.addEventListener('pointermove', move);
    return () => {
      dead = true;
      obs.disconnect();
      preferences.disconnect();
      motion.removeEventListener('change', update);
      document.removeEventListener('visibilitychange', update);
      hero.removeEventListener('pointermove', move);
      surface?.dispose();
    };
  }, []);
  return (
    <>
      <svg aria-hidden className={s.waves} viewBox="0 0 1440 640" preserveAspectRatio="none">
        <defs>
          <linearGradient id="light">
            <stop stopColor="#795aff" />
            <stop offset=".29" stopColor="#4436ab" stopOpacity=".08" />
            <stop offset=".55" stopColor="#488bff" />
            <stop offset=".7" stopColor="#4debff" />
            <stop offset=".84" stopColor="#7b5eff" />
            <stop offset="1" stopColor="#ba80ff" />
          </linearGradient>
          <path
            id="ribbon"
            d="M-50 367 C200 700 451 630 646 519 S 910 647 1201 414 S1446 345 1570 56"
          />
        </defs>
        <g fill="none" stroke="url(#light)">
          <use href="#ribbon" strokeWidth="60" opacity=".44" style={{ filter: 'blur(38px)' }} />
          <use href="#ribbon" strokeWidth="12" opacity=".55" style={{ filter: 'blur(8px)' }} />
          <use href="#ribbon" strokeWidth="2" opacity=".75" />
          {Array.from({ length: 20 }, (_, i) => (
            <path
              key={i}
              opacity={0.22 - i * 0.008}
              d={`M-50 ${367 + i * 6} C200 700 451 630 646 ${519 + i * 4} S910 ${647 - i * 7} 1201 ${414 + i * 5} S1446 345 1570 56`}
            />
          ))}
        </g>
      </svg>
      <canvas aria-hidden width="960" height="416" ref={ref} className={s.waves} />
    </>
  );
}
