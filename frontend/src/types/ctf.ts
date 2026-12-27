export type ChallengeTrack = 'WEB' | 'FORENSICS' | 'REVERSING' | 'CRYPTO'

export interface ChallengeCard {
  id: string
  title: string
  track: ChallengeTrack
  security_domain: string
  tier: 'INTRO' | 'INTERMEDIATE' | 'ADVANCED'
  summary: string
  artifact_filename: string | null
  sandbox_route: string | null
  completed: boolean
  guidance_viewed: boolean
}

export interface SubmissionRequest {
  challenge_id: string
  token: string
}

export interface SubmissionResponse {
  challenge_id: string
  accepted: boolean
  message: string
}

export interface Detail {
  challenge: ChallengeCard
  concept_guide: string
  exercise: { prompt: string; choices: { label: string }[] }
}
export interface Progress {
  total: number
  completed: number
  by_track: Record<ChallengeTrack, number>
  seed: number | null
}
export interface Sandbox {
  id: string
  title: string
  prompt: string
  choices: { id: string; label: string }[]
}
export interface Feedback {
  correct: boolean
  feedback: string
  result: string
}
