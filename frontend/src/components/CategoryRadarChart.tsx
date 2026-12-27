import { trackInfo, tracks } from '../tracks'
import type { ChallengeTrack } from '../types/ctf'

type Counts = Record<ChallengeTrack, number>
const delta = [
  [0, -1],
  [1, 0],
  [0, 1],
  [-1, 0],
]
function point(i: number, length: number) {
  const [x, y] = delta[i]
  return { x: 142 + x * length, y: 118 + y * length }
}
const polygon = (radii: number[]) => radii.map((r, i) => Object.values(point(i, r)).join(',')).join(' ')

export default function CategoryRadarChart({
  totals,
  completed,
}: {
  totals: Counts
  completed: Counts
}) {
  const percentages = tracks.map((track) =>
    totals[track] ? Math.min(100, Math.round((completed[track] * 100) / totals[track])) : 0,
  )
  const labels = tracks.map((t, i) => trackInfo[t].label + ' ' + percentages[i] + '%')
  return (
    <svg
      viewBox="0 0 284 236"
      className="radar"
      role="img"
      aria-label={'트랙별 완료율 · ' + labels.join(' · ')}
    >
      <title>전체 실습 중 완료한 비율</title>
      {tracks.map((t, i) => (
        <polygon
          key={t}
          fill={trackInfo[t].color}
          opacity=".055"
          points={[point(i, 0), point(i, 76), point((i + 1) % 4, 76)]
            .map((p) => p.x + ',' + p.y)
            .join(' ')}
        />
      ))}
      {[1, 2, 3, 4, 5].map((v) => (
        <polygon
          key={v}
          points={polygon(tracks.map(() => (76 * v) / 5))}
          fill="none"
          stroke={v === 5 ? '#52657c' : '#2b3a4d'}
        />
      ))}
      <path d="M142 42v152M66 118h152" stroke="#405570" strokeDasharray="2 3" />
      <polygon
        points={polygon(percentages.map((p) => p * 0.76))}
        stroke="#facc67"
        strokeWidth="2"
        fill="#fbbf24"
        fillOpacity=".18"
        strokeLinejoin="round"
      />
      {tracks.map((t, i) => {
        const edge = point(i, 76)
        const p = point(i, percentages[i] * 0.76)
        const label = point(i, i % 2 ? 111 : 99)
        return (
          <g key={t} fill={trackInfo[t].color}>
            <circle cx={edge.x} cy={edge.y} r="2.8" />
            {percentages[i] > 0 && (
              <circle cx={p.x} cy={p.y} r="4.5" stroke="#0a0e14" strokeWidth="1.5" />
            )}
            <text x={label.x} y={label.y - 3} textAnchor="middle">
              {trackInfo[t].short}
            </text>
            <text x={label.x} y={label.y + 12} textAnchor="middle" fill="#d1deee">
              {percentages[i]}%
            </text>
          </g>
        )
      })}
      <circle cx="142" cy="118" r="2.2" fill="#cbd5e1" />
    </svg>
  )
}
