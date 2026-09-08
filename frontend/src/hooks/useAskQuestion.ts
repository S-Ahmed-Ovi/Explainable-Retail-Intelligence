import { useCallback, useState } from 'react'
import { askQuestion } from '../services/api'
import type { AskResponse, ApiError } from '../types/api'

export const PROCESSING_STAGES = [
  'Understanding question...',
  'Retrieving SQL data...',
  'Checking knowledge graph...',
  'Searching business knowledge...',
  'Calculating metrics...',
  'Analyzing potential causes...',
  'Validating evidence...',
  'Generating explanation...',
]

interface UseAskQuestionState {
  loading: boolean
  response: AskResponse | null
  error: ApiError | null
  stageIndex: number
}

export function useAskQuestion() {
  const [state, setState] = useState<UseAskQuestionState>({
    loading: false,
    response: null,
    error: null,
    stageIndex: 0,
  })

  const ask = useCallback(async (question: string) => {
    setState({ loading: true, response: null, error: null, stageIndex: 0 })

    const interval = setInterval(() => {
      setState((prev) => ({
        ...prev,
        stageIndex: Math.min(prev.stageIndex + 1, PROCESSING_STAGES.length - 1),
      }))
    }, 550)

    try {
      const data = await askQuestion(question)
      clearInterval(interval)
      setState({ loading: false, response: data, error: null, stageIndex: PROCESSING_STAGES.length - 1 })
    } catch (err) {
      clearInterval(interval)
      setState({ loading: false, response: null, error: err as ApiError, stageIndex: 0 })
    }
  }, [])

  const reset = useCallback(() => {
    setState({ loading: false, response: null, error: null, stageIndex: 0 })
  }, [])

  return { ...state, ask, reset }
}
