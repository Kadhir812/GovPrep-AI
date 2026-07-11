import { useEffect, useRef, useState } from 'react'
import { useSubjects } from '../../hooks/useStudy'

interface SubjectSelectorProps {
  selectedSubjects: string[]
  onChange: (subjects: string[]) => void
}

/** Dropdown scoping the Study Agent's retrieval to selected subjects
 * (History, Geography, Political Science, ...), populated from
 * GET /study/subjects. Same posture as BookSelector: nothing checked means
 * every subject is searched - the selector only narrows on request. Hidden
 * entirely when the corpus has no subject metadata yet. */
export function SubjectSelector({ selectedSubjects, onChange }: SubjectSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)
  const subjectsQuery = useSubjects()

  useEffect(() => {
    if (!isOpen) return
    function handleOutsideClick(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [isOpen])

  const subjects = subjectsQuery.data?.subjects ?? []
  if (subjects.length === 0) return null

  function toggle(subject: string) {
    onChange(
      selectedSubjects.includes(subject)
        ? selectedSubjects.filter((selected) => selected !== subject)
        : [...selectedSubjects, subject],
    )
  }

  const buttonLabel =
    selectedSubjects.length === 0
      ? 'All subjects'
      : selectedSubjects.length === 1
        ? selectedSubjects[0]
        : `${selectedSubjects.length} of ${subjects.length} subjects selected`

  return (
    <div ref={containerRef} className="relative inline-block">
      <label className="block text-sm font-medium text-gray-700">Subject</label>
      <button
        type="button"
        onClick={() => setIsOpen((open) => !open)}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        className="mt-1 flex w-72 items-center justify-between rounded border border-gray-300 bg-white px-3 py-2 text-left text-sm text-gray-900 capitalize focus:border-blue-500 focus:outline-none"
      >
        <span className="truncate">{buttonLabel}</span>
        <span aria-hidden className="ml-2 text-gray-400">
          ▾
        </span>
      </button>

      {isOpen && (
        <div className="absolute z-10 mt-1 w-72 rounded border border-gray-200 bg-white p-2 shadow-lg">
          <p className="px-1 pb-2 text-xs text-gray-500">
            {selectedSubjects.length === 0
              ? 'All subjects are searched. Select one or more to narrow the search.'
              : `Searching ${selectedSubjects.length} of ${subjects.length} subjects.`}
          </p>
          <div className="max-h-56 space-y-1 overflow-y-auto">
            {subjects.map((subject) => (
              <label
                key={subject}
                className="flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-sm text-gray-900 capitalize hover:bg-gray-50"
              >
                <input
                  type="checkbox"
                  checked={selectedSubjects.includes(subject)}
                  onChange={() => toggle(subject)}
                  className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                />
                <span className="truncate">{subject}</span>
              </label>
            ))}
          </div>
          {selectedSubjects.length > 0 && (
            <button
              type="button"
              onClick={() => onChange([])}
              className="mt-2 px-1 text-xs text-blue-600 transition hover:text-blue-700"
            >
              Clear selection (search all subjects)
            </button>
          )}
        </div>
      )}
    </div>
  )
}
