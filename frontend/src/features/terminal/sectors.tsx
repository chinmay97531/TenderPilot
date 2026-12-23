'use client';
import Image from 'next/image';
import Link from 'next/link';
import { useRef, useState } from 'react';
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  TrainFront,
  BookOpen,
  Sun,
  Factory,
  Wheat,
  Server,
  Hospital,
  HardHat,
  Shield,
} from 'lucide-react';
import s from './terminal.module.css';

const sectors = [
  ['Infrastructure', 'construction', '1504307651254-35680f356dfd', HardHat],
  ['Healthcare', 'medical', '1519494026892-80bbd2d6fd0d', Hospital],
  ['Energy', 'solar', '1509391366360-2e959784a276', Sun],
  ['Technology', 'computer', '1558494949-ef010cbdcc31', Server],
  ['Transportation', 'railway', '1474487548417-781cb71495f3', TrainFront],
  ['Defence', 'defence', '1508614589041-895b88991e3e', Shield],
  ['Education', 'school', '1481627834876-b7833e8f5570', BookOpen],
  ['Agriculture', 'agriculture', '1500382017468-9049fed747ef', Wheat],
  ['Manufacturing', 'machinery', '1581091226825-a6a2a5aee158', Factory],
] as const;

export function Sectors() {
  const [active, setActive] = useState(0);
  const touch = useRef(0);
  const step = (by: number) => setActive((i) => (i + by + sectors.length) % sectors.length);
  return (
    <section
      className={s.carousel}
      aria-labelledby="sector-heading"
      onKeyDown={(e) => {
        if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
          e.preventDefault();
          step(e.key === 'ArrowLeft' ? -1 : 1);
        }
      }}
    >
      <h2 id="sector-heading">Explore procurement opportunities by sector</h2>
      <div
        className={s.gallery}
        onTouchStart={(e) => {
          touch.current = e.touches[0].clientX;
        }}
        onTouchEnd={(e) => {
          const dx = e.changedTouches[0].clientX - touch.current;
          if (Math.abs(dx) > 40) step(dx > 0 ? -1 : 1);
        }}
      >
        {sectors.map(([sector, q, photo, Icon], i) => {
          const offset = ((i - active + 13) % 9) - 4;
          const distance = Math.abs(offset);
          return (
            <Link
              className={s.sector}
              href={'/tenders?q=' + q}
              prefetch={false}
              key={sector}
              title={'Explore ' + sector}
              aria-label={'Explore ' + sector}
              aria-current={distance === 0}
              tabIndex={distance ? -1 : 0}
              aria-hidden={distance > 0}
              style={{
                zIndex: 5 - distance,
                transform:
                  'translateX(' +
                  Math.sign(offset) * [0, 99, 177, 242, 294][distance] +
                  '%) rotateY(' +
                  -offset * 9 +
                  'deg) scale(' +
                  [1, 0.83, 0.72, 0.61, 0.53][distance] +
                  ')',
              }}
              onClick={(e) => {
                if (distance) {
                  e.preventDefault();
                  setActive(i);
                }
              }}
            >
              <Image src={'/sectors/' + photo + '.webp'} alt="" fill unoptimized />
              <span>
                <Icon size={23} />
                {distance === 0 && (
                  <>
                    {sector}
                    <ArrowUpRight size={17} />
                  </>
                )}
              </span>
            </Link>
          );
        })}
        <button className={s.previous} aria-label="Previous sector" onClick={() => step(-1)}>
          <ChevronLeft />
        </button>
        <button className={s.next} aria-label="Next sector" onClick={() => step(1)}>
          <ChevronRight />
        </button>
      </div>
      <div className={s.dots}>
        {sectors.map(([sector], i) => (
          <button
            aria-pressed={i === active}
            aria-label={'Show ' + sector}
            title={sector}
            key={sector}
            onClick={() => setActive(i)}
          />
        ))}
      </div>
    </section>
  );
}
