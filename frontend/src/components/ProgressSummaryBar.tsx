import { useState } from 'react'
import { Hammer, TriangleAlert } from 'lucide-react'
import type { ChallengeCard, Progress } from '../types/ctf'
import { countTracks, tracks, trackInfo } from '../tracks'
import CategoryRadarChart from './CategoryRadarChart'
import { api, message } from '../api/client'

interface Props {
  cards: ChallengeCard[]
  stats: Progress
  busy: boolean
  lock: (v: boolean) => void
  update: (seed: number) => Promise<void>
}

export default function ProgressSummaryBar({ cards, stats, busy, lock, update }: Props) {
  const { seed, total, completed } = stats
  const [value, edit] = useState(String(seed ?? 2026))
  const [confirm, ask] = useState(false)
  const [note, notify] = useState('')
  const [error, fail] = useState('')
  const valid = /^(?:0|[1-9]\d{0,9})$/.test(value) && Number(value) <= 2147483647
  const changes = seed !== null && Number(value) !== seed
  const totals = countTracks(cards)
  async function rebuild() {
    if (!valid || busy) return
    if (changes && !confirm) {
      ask(true)
      return
    }
    lock(true)
    notify('')
    fail('')
    try {
      const result = await api.rebuild(Number(value))
      edit(String(result.seed))
      await update(result.seed)
      notify(result.seed + ' 시드로 ' + result.rebuilt + '개 자료를 다시 만들었습니다.')
    } catch (e) {
      fail(message(e))
    } finally {
      lock(false)
      ask(false)
    }
  }
  return (
    <aside aria-label="학습 현황">
      <section className="progress">
        <div className="progress-label">
          <h2>학습 진도</h2>
          <strong>{total ? Math.round((completed * 100) / total) : 0}%</strong>
        </div>
        <div
          className="meter"
          role="progressbar"
          aria-label="완료한 챌린지"
          aria-valuenow={completed}
          aria-valuemin={0}
          aria-valuemax={total}
        >
          {cards.map((c) => (
            <span
              key={c.id}
              style={{ background: c.completed ? trackInfo[c.track].color : undefined }}
            />
          ))}
        </div>
        <p aria-live="polite">
          {completed} / {total}개 완료
        </p>
        <CategoryRadarChart totals={totals} completed={stats.by_track} />
        <div className="legend">
          {tracks.map((t) => {
            const Icon = trackInfo[t].icon
            return (
              <div key={t}>
                <Icon color={trackInfo[t].color} />
                <span>{trackInfo[t].label}</span>
                <b>
                  {stats.by_track[t]} / {totals[t]}
                </b>
              </div>
            )
          })}
        </div>
      </section>
      <section className="factory">
        <div>
          <h2>실습 자료</h2>
          <small>SEED {seed ?? '—'}</small>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void rebuild()
          }}
        >
          <label htmlFor="seed">빌드 시드</label>
          <input
            id="seed"
            inputMode="numeric"
            autoComplete="off"
            aria-invalid={!valid}
            disabled={busy}
            value={value}
            onChange={(e) => {
              ask(false)
              edit(e.target.value)
              fail('')
              notify('')
            }}
          />
          {!valid && <p role="alert">0부터 2147483647까지 정수를 입력하세요.</p>}
          {confirm ? (
            <div className="confirm">
              <p>
                <TriangleAlert />
                시드를 바꾸면 모든 제출 기록과 진도가 초기화됩니다. 기존 ZIP 자료도 교체됩니다.
              </p>
              <button type="submit" className="danger" disabled={busy}>
                {busy ? '리빌드 중…' : '초기화 후 리빌드'}
              </button>
              <button type="button" onClick={() => ask(false)} disabled={busy}>
                취소
              </button>
            </div>
          ) : (
            <>
              <button className="rebuild" disabled={!valid || busy}>
                <Hammer />
                {busy ? '리빌드 중…' : '시드 리빌드'}
              </button>
              <p>같은 시드로 다시 만들면 진도가 유지됩니다.</p>
            </>
          )}
          {note && <p role="status">{note}</p>}
          {error && <p role="alert">{error}</p>}
        </form>
      </section>
    </aside>
  )
}
