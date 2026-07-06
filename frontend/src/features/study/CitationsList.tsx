import type { StudyCitationResponse } from '../../types/study'

interface CitationsListProps {
  citations: StudyCitationResponse[]
}

export function CitationsList({ citations }: CitationsListProps) {
  if (citations.length === 0) {
    return <p className="text-sm text-gray-500 italic">No citations for this answer.</p>
  }

  return (
    <ol className="space-y-2">
      {citations.map((citation, index) => (
        <li key={citation.chunk_id} className="text-sm text-gray-700">
          <span className="font-medium text-gray-900">[{index + 1}]</span> {citation.document_name}
          {citation.section && <span className="text-gray-500"> — {citation.section}</span>}
          <span className="text-gray-500"> (p. {citation.page})</span>
        </li>
      ))}
    </ol>
  )
}
