import React from "react";

export function BrandMark({ className = "h-6 w-6" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 28 28"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={className}
    >
      <rect
        x="2"
        y="2"
        width="24"
        height="24"
        rx="6"
        stroke="var(--accent-primary)"
        strokeWidth="1.75"
        fill="var(--accent-primary-muted)"
      />
      <circle cx="14" cy="14" r="6.5" stroke="var(--accent-primary)" strokeWidth="1.5" />
      <path
        d="M8.5 16.5C10.5 16.5 11.2 11.5 14 11.5C16.8 11.5 17.5 15.5 19.5 15.5"
        stroke="var(--text-primary)"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
