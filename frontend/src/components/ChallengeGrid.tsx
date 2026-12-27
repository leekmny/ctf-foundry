import { useState, type KeyboardEvent } from 'react'
import { ArrowUpRight, Check } from 'lucide-react'
import type { ChallengeCard, ChallengeTrack } from '../types/ctf'
import { tracks, trackInfo, tiers } from '../tracks'
const categories = ['ALL', ...tracks] as const

export default function ChallengeGrid({
  cards,
  choose,
  busy,
}: {
  cards: ChallengeCard[]
  choose: (item: ChallengeCard) => void
  busy: boolean
}) {
  const [category, filter] = useState<ChallengeTrack | 'ALL'>('ALL')
  const visible = cards.filter((card) => category === 'ALL' || card.track === category)
  function move(e: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = categories.length - 1
    const next =
      e.key === 'Home'
        ? 0
        : e.key === 'End'
          ? last
          : e.key === 'ArrowLeft'
            ? (index || last + 1) - 1
            : e.key === 'ArrowRight'
              ? (index + 1) % (last + 1)
              : null
    if (next === null) return
    e.preventDefault()
    filter(categories[next])
    document.getElementById('tab-' + categories[next])?.focus()
  }
  return (
    <section className="board" aria-label="챌린지 목록">
      <div className="tabs" role="tablist" aria-label="트랙 필터">
        {categories.map((t, i) => (
          <button
            id={'tab-' + t}
            key={t}
            role="tab"
            aria-selected={t === category}
            aria-controls="challenges"
            tabIndex={t === category ? 0 : -1}
            className={t}
            onClick={() => filter(t)}
            onKeyDown={(e) => move(e, i)}
          >
            {t}
            <small>{t === 'ALL' ? cards.length : cards.filter((c) => c.track === t).length}</small>
          </button>
        ))}
      </div>
      <div id="challenges" role="tabpanel" aria-labelledby={'tab-' + category} className="grid">
        {visible.map((c) => {
          const Icon = trackInfo[c.track].icon
          const tier = c.tier === 'INTRO' ? 1 : c.tier === 'INTERMEDIATE' ? 2 : 3
          return (
            <button
              className={'challenge ' + c.track + (c.completed ? ' solved' : '')}
              key={c.id}
              disabled={busy}
              aria-haspopup="dialog"
              aria-label={c.id + ' ' + c.title}
              aria-describedby={'state-' + c.id}
              onClick={() => choose(c)}
            >
              <span className="card-top">
                <Icon />
                <code>{c.id}</code>
                {c.completed ? <Check /> : <ArrowUpRight />}
              </span>
              <strong>{c.title}</strong>
              <span className="meta" id={'state-' + c.id}>
                <span className="level" aria-hidden="true">
                  {[1, 2, 3].map((n) => (
                    <i key={n} className={n <= tier ? 'on' : ''} />
                  ))}
                </span>
                {tiers[c.tier]}
                <span>{c.completed ? '완료' : c.guidance_viewed ? '이어 풀기' : '미완료'}</span>
              </span>
            </button>
          )
        })}
        {!visible.length && <p className="blank">표시할 챌린지가 없습니다. 실습 자료를 리빌드하세요.</p>}
      </div>
    </section>
  )
}
