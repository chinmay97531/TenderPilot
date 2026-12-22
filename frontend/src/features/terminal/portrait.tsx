import { FileText, ShieldCheck } from 'lucide-react';
import { tenders } from '@/features/real/engine';
import Link from 'next/link';
import s from './terminal.module.css';

// Stylised dotted illustration. No administrative boundaries or geographic observations.
const outline =
  'M108 13L120 6 136 12 150 26 168 30 185 23 199 30 193 43 185 48 193 57 184 66 165 66 172 84 190 94 181 106 194 114 214 124 226 128 235 130 249 135 258 132 259 119 266 116 271 126 270 136 285 141 297 139 309 145 329 141 337 134 328 129 337 119 350 119 357 108 370 106 392 95 398 105 406 103 412 114 422 118 404 128 393 130 384 140 390 148 382 155 381 170 371 172 365 183 362 199 354 207 349 184 344 182 337 196 332 185 336 173 343 164 326 165 318 157 307 160 292 151 274 146 277 154 267 163 273 170 285 172 280 180 273 183 279 198 274 210 261 211 253 204 249 217 230 221 227 236 213 244 196 261 182 268 181 279 166 286 164 302 167 322 159 333 161 348 153 353 151 368 145 378 151 384 140 390 132 404 113 416 108 408 100 380 91 354 77 334 72 315 67 300 59 274 56 252 53 238 61 224 56 213 47 219 46 230 30 238 18 227 7 211 23 215 35 206 19 209 4 198 2 187 14 190 26 184 37 189 43 179 35 170 27 157 18 151 16 138 28 125 39 131 52 122 61 108 71 103 79 84 89 82 98 70 85 61 84 49 94 44 91 34 81 24 90 17 101 19Z';
export function Portrait() {
  return (
    <div className={s.portrait}>
      <svg aria-hidden viewBox="0 0 440 440" className={s.map}>
        <defs>
          <linearGradient id="spectrum" x2="1" y2=".55">
            <stop stopColor="#4afcff" />
            <stop offset=".42" stopColor="#69caff" />
            <stop offset=".68" stopColor="#9280ff" />
            <stop offset="1" stopColor="#65f5ff" />
          </linearGradient>
          <pattern
            id="dots"
            patternUnits="userSpaceOnUse"
            width="12"
            height="10"
            patternTransform="rotate(-9)"
          >
            <g fill="white">
              <circle cx="2" cy="2" r="1.4" />
              <circle cx="8" cy="2" r="1.15" opacity=".6" />
              <circle cx="5" cy="7" r="1.1" />
              <circle cx="11" cy="7" r=".92" opacity=".8" />
            </g>
          </pattern>
          <mask id="matrix">
            <rect width="100%" height="100%" fill="url(#dots)" />
            <path d={outline} stroke="white" fill="none" strokeWidth="2.6" strokeDasharray="2 2" />
          </mask>
          <path id="india" d={outline} />
        </defs>
        <g fill="none" stroke="#7799ff" opacity=".4">
          <circle cx="193" cy="211" r="194" strokeDasharray="2 8" />
          <circle cx="193" cy="211" r="166" opacity=".45" />
          <ellipse
            cx="205"
            cy="216"
            rx="243"
            ry="95"
            transform="rotate(-24 205 216)"
            strokeDasharray="4 6"
          />
        </g>
        <use
          href="#india"
          fill="url(#spectrum)"
          fillOpacity=".13"
          stroke="url(#spectrum)"
          strokeWidth="5"
          style={{ filter: 'blur(7px)' }}
        />
        <use
          href="#india"
          fill="url(#spectrum)"
          stroke="url(#spectrum)"
          strokeWidth="4"
          mask="url(#matrix)"
        />
        <g fill="none" stroke="#a3dfff" strokeDasharray="3 4" className={s.connect}>
          <path d="M151 145Q183 84 310 84" />
          <path d="M77 246Q90 307 247 307" />
          <path d="M77 246Q75 152 151 145Q238 213 134 326" />
        </g>
        {[
          [151, 145],
          [77, 246],
          [134, 326],
          [253, 197],
        ].map(([x, y]) => (
          <g key={x} transform={'translate(' + x + ' ' + y + ')'}>
            <circle r="15" fill="#44d9ff" opacity=".19" />
            <circle r="9" fill="none" stroke="#80ebff" />
            <circle r="4" fill="white" style={{ filter: 'drop-shadow(0 0 6px cyan)' }} />
          </g>
        ))}
      </svg>
      <Link href="/real" className={s.float}>
        <FileText aria-hidden />
        <span>
          Archived notice<strong>{tenders[0].buyer} · Repairs</strong>
        </span>
      </Link>
      <Link href="/judge" className={s.float}>
        <ShieldCheck aria-hidden />
        <span>
          EMD check · p. 5<strong>{tenders[0].emdLabel}</strong>
        </span>
      </Link>
      <small>Illustrative map · Archived example</small>
    </div>
  );
}
