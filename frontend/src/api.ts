import type { AskResponse, DocumentSummary, RuntimeSettings } from './types';

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || '/apps/knowledgeops-rag';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBaseUrl.replace(/\/$/, '')}${path}`, init);
  if (!response.ok) {
    const rawDetail = await response.text();
    let detail = rawDetail;
    try {
      const parsed = JSON.parse(rawDetail) as { detail?: string };
      detail = parsed.detail || rawDetail;
    } catch {
      // Keep non-JSON error responses intact.
    }
    throw new Error(detail || `Request failed with ${response.status}`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function getRuntimeSettings(): Promise<RuntimeSettings> {
  return request<RuntimeSettings>('/api/settings');
}

export function updateRuntimeSettings(
  settings: RuntimeSettings,
  adminPassword: string
): Promise<RuntimeSettings> {
  return request<RuntimeSettings>('/api/settings', {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      'X-Settings-Password': adminPassword
    },
    body: JSON.stringify(settings)
  });
}

export function listDocuments(): Promise<DocumentSummary[]> {
  return request<DocumentSummary[]>('/api/documents');
}

export function askQuestion(question: string): Promise<AskResponse> {
  return request<AskResponse>('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question })
  });
}

export function uploadDocument(
  file: File,
  tags: string,
  saveOriginal: boolean
): Promise<DocumentSummary> {
  const body = new FormData();
  body.append('file', file);
  body.append('tags', tags);
  body.append('save_original', String(saveOriginal));
  return request<DocumentSummary>('/api/documents', {
    method: 'POST',
    body
  });
}

export function deleteDocument(documentId: string): Promise<void> {
  return request<void>(`/api/documents/${documentId}`, { method: 'DELETE' });
}

export function resetDemoData(): Promise<void> {
  return request<void>('/api/reset', { method: 'POST' });
}

export function submitFeedback(traceId: string, helpful: boolean, reason: string): Promise<void> {
  return request<void>(`/api/answers/${encodeURIComponent(traceId)}/feedback`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ helpful, reason })
  });
}
