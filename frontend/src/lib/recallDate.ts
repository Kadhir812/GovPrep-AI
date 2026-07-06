function today(): string {
  return new Date().toISOString().slice(0, 10)
}

export function isOverdue(nextRevision: string): boolean {
  return nextRevision < today()
}

export function isDueToday(nextRevision: string): boolean {
  return nextRevision === today()
}
