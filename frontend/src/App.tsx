import { useEffect, useRef, useState } from 'react'
import { RefreshCw, UserRound } from 'lucide-react'
import { api, message } from './api/client'
import type { ChallengeCard, Progress } from './types/ctf'
import ProgressSummaryBar from './components/ProgressSummaryBar'
import ChallengeDrawer from './components/ChallengeDrawer'
import ChallengeGrid from './components/ChallengeGrid'

interface Board {
  cards: ChallengeCard[]
  stats: Progress
}
export default function App() {
  const [board, show] = useState<Board>()
  const [active, select] = useState<string>()
  const [sandbox, reachable] = useState<boolean>()
  const [busy, lock] = useState(false)
  const [error, fail] = useState('')
  const [cooldown, limit] = useState(0)
  const query = useRef<AbortController | null>(null)
  async function load() {
    query.current?.abort()
    const ctrl = new AbortController()
    query.current = ctrl
    fail('')
    api
      .health(ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted) reachable(data.sandbox_reachable)
      })
      .catch(() => {
        if (!ctrl.signal.aborted) reachable(false)
      })
    try {
      const [data, stats] = await Promise.all([api.challenges(ctrl.signal), api.progress(ctrl.signal)])
      if (!ctrl.signal.aborted) show({ cards: data.items, stats })
    } catch (e) {
      if (ctrl.signal.aborted) return
      show(undefined)
      fail(message(e))
    }
  }
  useEffect(() => {
    void load()
    return () => query.current?.abort()
  }, [])
  useEffect(() => {
    if (!cooldown) return
    const timer = setTimeout(() => limit((v) => Math.max(0, v - 1)), 1000)
    return () => clearTimeout(timer)
  }, [cooldown])
  const card = board?.cards.find((c) => c.id === active)
  function mark(completed: boolean) {
    if (!card) return
    show((old) => {
      if (!old) return old
      const before = old.cards.find((c) => c.id === card.id)
      if (!before) return old
      const updated = { ...before, guidance_viewed: true, completed: completed || before.completed }
      const stats = old.stats
      return {
        cards: old.cards.map((c) => (c.id === card.id ? updated : c)),
        stats:
          !completed || before.completed
            ? stats
            : {
                ...stats,
                completed: stats.completed + 1,
                by_track: { ...stats.by_track, [card.track]: stats.by_track[card.track] + 1 },
              },
      }
    })
  }
  return (
    <>
      <header>
        <div className="wrap masthead">
          <h1>
            <img src="/mark.svg" height="38" width="38" alt="" />
            CTF Foundry
          </h1>
          <div className="account">
            <UserRound />
            local-player
          </div>
          <span className={'health' + (sandbox ? ' online' : '')}>
            {sandbox === undefined
              ? '연결 확인 중'
              : sandbox
                ? 'WEB 실습 연결됨'
                : 'WEB 실습 연결 안 됨'}
          </span>
        </div>
      </header>
      <main className="wrap">
        <div className="intro">
          <h2>챌린지</h2>
          <p>문제를 열고 실습 자료를 분석한 뒤 결과를 제출하세요.</p>
        </div>
        {error ? (
          <div role="alert">
            {error}
            <button onClick={() => void load()}>
              <RefreshCw />
              다시 시도
            </button>
          </div>
        ) : !board ? (
          <p role="status" className="blank">
            학습 진도를 불러오는 중입니다.
          </p>
        ) : (
          <div className="layout">
            <ProgressSummaryBar
              cards={board.cards}
              stats={board.stats}
              busy={busy}
              lock={lock}
              update={load}
            />
            <ChallengeGrid cards={board.cards} choose={(c) => select(c.id)} busy={busy} />
          </div>
        )}
        {card && (
          <ChallengeDrawer
            key={card.id}
            card={card}
            close={() => select(undefined)}
            opened={() => mark(false)}
            solved={() => mark(true)}
            cooldown={cooldown}
            limit={limit}
          />
        )}
      </main>
    </>
  )
}
