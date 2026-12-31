import { useDeleteAnalysis } from '../api/analyses'
import { ConfirmDelete } from './ConfirmDelete'

export function DeleteAnalysis({
  id,
  name,
  onDeleted,
}: {
  id: string
  name: string
  onDeleted?: () => void
}) {
  const remove = useDeleteAnalysis()
  return (
    <ConfirmDelete
      description={`Delete the analysis of ${name}`}
      question="Delete this analysis and its findings?"
      pending={remove.isPending}
      error={remove.error}
      onConfirm={() => remove.mutate(id, { onSuccess: onDeleted })}
    />
  )
}
