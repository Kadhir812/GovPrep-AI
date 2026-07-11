import { useState, type ChangeEvent, type FormEvent } from 'react'

interface UploadDocumentFormProps {
  onSubmit: (file: File) => void
  isPending: boolean
  isError: boolean
  errorMessage: string | null
}

export function UploadDocumentForm({ onSubmit, isPending, isError, errorMessage }: UploadDocumentFormProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    setSelectedFile(event.target.files?.[0] ?? null)
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedFile) return
    onSubmit(selectedFile)
  }

  return (
    <div className="rounded-lg bg-white p-6 shadow-sm dark:bg-gray-800">
      <h1 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Knowledge base</h1>
      <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
        Upload a PDF, TXT, or Markdown file (up to 35MB). It's ingested in the background - the row below
        will update as parsing, chunking, and embedding progress.
      </p>

      <form className="mt-4 flex flex-wrap items-center gap-3" onSubmit={handleSubmit}>
        <input
          type="file"
          accept=".pdf,.txt,.md"
          required
          onChange={handleFileChange}
          className="block text-sm text-gray-700 file:mr-3 file:rounded file:border-0 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-medium file:text-gray-700 hover:file:bg-gray-200 dark:text-gray-300 dark:file:bg-gray-700 dark:file:text-gray-200 dark:hover:file:bg-gray-600"
        />
        <button
          type="submit"
          disabled={isPending || !selectedFile}
          className="rounded bg-blue-600 px-4 py-2 text-sm text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {isPending ? 'Uploading…' : 'Upload'}
        </button>
      </form>

      {isError && <p className="mt-2 text-sm text-red-600">{errorMessage ?? 'Upload failed. Please try again.'}</p>}
    </div>
  )
}
