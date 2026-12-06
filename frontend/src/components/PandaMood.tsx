export default function PandaMood({ mood }: { mood: "happy" | "sad" }) {
  return <svg className={`panda-mood panda-${mood}`} viewBox="0 0 48 48" role="img" aria-label={mood === "happy" ? "Gấu trúc vui" : "Gấu trúc buồn"}>
    <circle cx="11" cy="11" r="8" fill="#151a17" />
    <circle cx="37" cy="11" r="8" fill="#151a17" />
    <path d="M24 5C13 5 5 13 5 25s8 19 19 19 19-7 19-19S35 5 24 5Z" fill="#fff" stroke="#151a17" strokeWidth="2" />
    <ellipse cx="15.5" cy="22" rx="6" ry="8" transform="rotate(28 15.5 22)" fill="#151a17" />
    <ellipse cx="32.5" cy="22" rx="6" ry="8" transform="rotate(-28 32.5 22)" fill="#151a17" />
    <circle cx="17" cy="21" r="1.7" fill="#fff" />
    <circle cx="31" cy="21" r="1.7" fill="#fff" />
    <path d={mood === "happy" ? "M20 29q4 6 8 0" : "M20 34q4-6 8 0"} fill="none" stroke="#151a17" strokeWidth="2.5" strokeLinecap="round" />
    {mood === "sad" && <path d="M39 24q4 5 0 9" fill="none" stroke="#59a9e8" strokeWidth="2" strokeLinecap="round" />}
  </svg>;
}
