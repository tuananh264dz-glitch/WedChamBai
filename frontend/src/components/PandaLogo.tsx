export default function PandaLogo({ className = "", size = 40 }: { className?: string; size?: number }) {
  return <svg className={className} width={size} height={size} viewBox="0 0 48 48" role="img" aria-label="PandaCode">
    <circle cx="11" cy="11" r="8" fill="#151a17" />
    <circle cx="37" cy="11" r="8" fill="#151a17" />
    <path d="M24 5c-11 0-19 8-19 20s8 19 19 19 19-7 19-19S35 5 24 5Z" fill="#fff" stroke="#151a17" strokeWidth="2" />
    <ellipse cx="15.5" cy="22" rx="6" ry="8" transform="rotate(28 15.5 22)" fill="#151a17" />
    <ellipse cx="32.5" cy="22" rx="6" ry="8" transform="rotate(-28 32.5 22)" fill="#151a17" />
    <circle cx="17" cy="21" r="1.7" fill="#fff" />
    <circle cx="31" cy="21" r="1.7" fill="#fff" />
    <path d="M21 29q3-3 6 0-1 4-3 4t-3-4Z" fill="#151a17" />
  </svg>;
}
