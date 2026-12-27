import { Globe, ScanSearch, Braces, ShieldCheck } from 'lucide-react'
import type { ChallengeCard, ChallengeTrack } from './types/ctf'
export const tracks: ChallengeTrack[] = ['WEB', 'FORENSICS', 'REVERSING', 'CRYPTO']
export const trackInfo = {
  WEB: { icon: Globe, color: '#38BDF8', label: '웹', short: 'WEB' },
  FORENSICS: { icon: ScanSearch, color: '#34D399', label: '포렌식', short: 'FOR' },
  REVERSING: { icon: Braces, color: '#F59E0B', label: '리버싱', short: 'REV' },
  CRYPTO: { icon: ShieldCheck, color: '#A78BFA', label: '암호 운용', short: 'CRY' },
}
export const tiers = { INTRO: '입문', INTERMEDIATE: '중급', ADVANCED: '고급' }
export function countTracks(cards: ChallengeCard[]) {
  return Object.fromEntries(
    tracks.map((track) => [track, cards.filter((item) => item.track === track).length]),
  ) as Record<ChallengeTrack, number>
}
