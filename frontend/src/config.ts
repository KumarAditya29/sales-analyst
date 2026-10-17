import examples from './examples.json'

// One list of example questions and the default user, shared with backend/scripts/check_examples.py,
// which checks that this user gets an answer to every question.
export const DEFAULT_USER: string = examples.defaultUser as string
export const EXAMPLE_QUESTIONS: { label: string; text: string }[] = examples.questions
