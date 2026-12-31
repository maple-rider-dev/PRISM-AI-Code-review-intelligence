import { useState } from 'react'
import { buttonClass } from './ui'

/** A delete button that asks before it deletes. */
export function ConfirmDelete({
  label = 'Delete',
  description,
  question,
  pending,
  error,
  onConfirm,
}: {
  label?: string
  /** What the button deletes, for screen readers. */
  description?: string
  question: string
  pending: boolean
  error: Error | null
  onConfirm: () => void
}) {
  const [asking, setAsking] = useState(false)

  if (!asking) {
    return (
      <button
        type="button"
        className={buttonClass}
        aria-label={description}
        onClick={() => setAsking(true)}
      >
        {label}
      </button>
    )
  }
  return (
    <div role="group" aria-label="Confirm deletion" className="flex flex-wrap items-center gap-2">
      <span className="text-sm">{question}</span>
      <button
        type="button"
        autoFocus
        className={buttonClass}
        disabled={pending}
        onClick={() => setAsking(false)}
      >
        Keep
      </button>
      <button
        type="button"
        className={`${buttonClass} text-danger`}
        disabled={pending}
        onClick={onConfirm}
      >
        Delete
      </button>
      {error && (
        <span role="alert" className="text-sm text-danger">
          {error.message}
        </span>
      )}
    </div>
  )
}
