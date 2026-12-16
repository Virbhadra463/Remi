export function Landscape() {
  return (
    <svg
      className="scenery"
      viewBox="0 0 640 525"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <pattern
          id="hatch"
          patternUnits="userSpaceOnUse"
          width="9"
          height="9"
          patternTransform="rotate(32)"
        >
          <path d="M1 0v9" stroke="#182c72" strokeWidth="2" opacity=".16" />
        </pattern>
        <g id="pine" fill="#273d83">
          <path d="M0 0l-13 27h7l-13 22h10l-14 23h46L9 49h10L6 27h7z" />
          <path d="M-3 70h6v13h-6z" />
        </g>
      </defs>
      <g stroke="var(--mustard)" strokeWidth="4" strokeLinecap="round">
        {Array.from({ length: 17 }, (_, i) => (
          <path
            key={i}
            d="M437 32l2-14"
            transform={`rotate(${(i * 360) / 17},437,122)`}
          />
        ))}
      </g>
      <circle cx="437" cy="122" r="75" fill="var(--mustard)" />
      <g
        stroke="#2d438b"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="4"
      >
        <path d="M88 149q15-5 26 8 2-16 22-20M141 109q13-2 19 7 4-12 18-12M185 150q8-2 17 5 3-9 12-11" />
      </g>
      <path fill="var(--blue)" d="M13 391L272 77l220 314Z" />
      <path fill="#314789" d="m272 77 29 142-41 53 28 19-62 100h266z" />
      <path fill="url(#hatch)" d="m272 77 29 142-41 53 28 19-62 100h266z" />
      <path
        fill="var(--cream)"
        d="m272 77-85 103 31-12 17 24 36-45 28 18 16-8 28 21z"
      />
      <path fill="var(--lavender)" d="m166 391 275-195 187 195z" />
      <path fill="#acb9e0" d="m441 196-36 99 20 13-42 83h245z" />
      <path
        fill="var(--paper)"
        d="m441 196-72 51 38-7 14 15 23-20 26 14 16-6z"
      />
      <path
        d="M273 78l-3-53"
        stroke="#233576"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <path
        d="M272 25q16-8 30-2t29-1l-11 15 12 11q-13 8-30 1t-29 3z"
        fill="var(--red)"
      />
      <path
        fill="#758ac5"
        d="M14 391q160-50 233-35c73 15 140-40 216-18l165 53z"
      />
      <use href="#pine" transform="translate(94 315) scale(.94)" />
      <use href="#pine" transform="translate(58 341) scale(.61)" />
      <use href="#pine" transform="translate(535 296) scale(1.18)" />
      <use href="#pine" transform="translate(580 327) scale(.8)" />
      <path
        d="M5 393h627"
        stroke="#283d7f"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <path
        d="M-39 476c121-115 201 68 351 12s-34-60 15-88"
        stroke="var(--mustard)"
        strokeWidth="6"
        strokeDasharray="15 13"
      />
      <g transform="translate(300 344) rotate(8)">
        <path
          d="M29 56C25 51 5 34 5 20 5-8 52-9 52 21c0 13-18 29-23 35"
          fill="var(--red)"
        />
        <circle cx="28" cy="20" r="10" fill="var(--paper)" />
      </g>
    </svg>
  );
}
