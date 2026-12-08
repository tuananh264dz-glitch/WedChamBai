import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts";

export type Skill = { name: string; solved: number; total: number; percent: number };

export default function SkillRadar({ data }: { data: Skill[] }) {
  return <section className="profile-section">
    <h2>Kỹ năng thuật toán</h2>
    <ResponsiveContainer width="100%" height={280}>
      <RadarChart data={data} outerRadius="65%">
        <PolarGrid />
        <PolarAngleAxis dataKey="name" tick={{ fill: "currentColor", fontSize: 11 }}
          tickFormatter={(name: string) => name.length > 15 ? name.slice(0, 14) + "…" : name} />
        <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
        <Tooltip content={({ active, payload }) => {
          const skill = payload?.[0]?.payload as Skill | undefined;
          return active && skill ? <div className="pf-tip">{skill.name} · {skill.solved}/{skill.total} bài</div> : null;
        }} />
        <Radar dataKey="percent" stroke="#239558" fill="#36b873" fillOpacity={0.32} dot />
      </RadarChart>
    </ResponsiveContainer>
  </section>;
}
