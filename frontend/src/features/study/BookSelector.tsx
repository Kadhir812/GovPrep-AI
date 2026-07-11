import { useEffect, useRef, useState } from 'react'
import { useDocuments } from '../../hooks/useDocuments'
import { DocumentStatus } from '../../types/documents'

interface BookSelectorProps {
  selectedIds: string[]
  onChange: (ids: string[]) => void
}

/** Dropdown scoping the Study Agent's retrieval to selected books: the
 * button shows the current selection, the panel holds one checkbox per
 * ingested (completed) book so several can be picked. Nothing checked means
 * every book is searched, so the selector never blocks asking a question -
 * it only narrows on request. */
export function BookSelector({ selectedIds, onChange }: BookSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)
  const documentsQuery = useDocuments({ limit: 50, offset: 0 })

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

  const books = (documentsQuery.data?.items ?? []).filter((doc) => doc.status === DocumentStatus.Completed)
  if (books.length === 0) return null

  function toggle(id: string) {
    onChange(selectedIds.includes(id) ? selectedIds.filter((selected) => selected !== id) : [...selectedIds, id])
  }

  const buttonLabel =
    selectedIds.length === 0
      ? 'All books'
      : selectedIds.length === 1
        ? (books.find((book) => book.id === selectedIds[0])?.title ?? '1 book selected')
        : `${selectedIds.length} of ${books.length} books selected`

  return (
    <div ref={containerRef} className="relative inline-block">
      <label className="block text-sm font-medium text-gray-700">Search in</label>
      <button
        type="button"
        onClick={() => setIsOpen((open) => !open)}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        className="mt-1 flex w-72 items-center justify-between rounded border border-gray-300 bg-white px-3 py-2 text-left text-sm text-gray-900 focus:border-blue-500 focus:outline-none"
      >
        <span className="truncate">{buttonLabel}</span>
        <span aria-hidden className="ml-2 text-gray-400">
          ▾
        </span>
      </button>

      {isOpen && (
        <div className="absolute z-10 mt-1 w-72 rounded border border-gray-200 bg-white p-2 shadow-lg">
          <p className="px-1 pb-2 text-xs text-gray-500">
            {selectedIds.length === 0
              ? 'All books are searched. Select one or more to narrow the search.'
              : `Searching ${selectedIds.length} of ${books.length} books.`}
          </p>
          <div className="max-h-56 space-y-1 overflow-y-auto">
            {books.map((book) => (
              <label
                key={book.id}
                className="flex cursor-pointer items-center gap-2 rounded px-1 py-1 text-sm text-gray-900 hover:bg-gray-50"
              >
                <input
                  type="checkbox"
                  checked={selectedIds.includes(book.id)}
                  onChange={() => toggle(book.id)}
                  className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                />
                <span className="truncate">{book.title}</span>
                {book.total_pages !== null && (
                  <span className="shrink-0 text-xs text-gray-400">({book.total_pages} p)</span>
                )}
              </label>
            ))}
          </div>
          {selectedIds.length > 0 && (
            <button
              type="button"
              onClick={() => onChange([])}
              className="mt-2 px-1 text-xs text-blue-600 transition hover:text-blue-700"
            >
              Clear selection (search all books)
            </button>
          )}
        </div>
      )}
    </div>
  )
}
