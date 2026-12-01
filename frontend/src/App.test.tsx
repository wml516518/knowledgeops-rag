import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import type { AskResponse, RuntimeSettings } from './types';

const fetchMock = vi.fn();
const originalFetch = globalThis.fetch;

const defaultSettings: RuntimeSettings = {
  embedding_base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  embedding_model: 'text-embedding-v3',
  embedding_dimensions: 1024,
  chat_base_url: 'https://api.deepseek.com',
  chat_model: 'deepseek-V4-flash'
};

const answer: AskResponse = {
  answer: 'Restart the Render service and inspect deployment logs.',
  status: 'grounded',
  validation: 'references_and_quotes_checked',
  trace_id: 'quality-trace',
  claims: [{ text: 'Inspect deployment logs.', source_ids: ['chunk-1'], evidence_quote: 'runtime logs' }],
  citations: [
    {
      chunk_id: 'chunk-1',
      document_id: 'doc-render',
      document_title: 'Render Deploy Runbook',
      content: 'Check build logs, runtime logs, and health checks.',
      similarity: 0.91,
      chunk_index: 1
    }
  ]
};

function jsonResponse(data: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    text: async () => JSON.stringify(data),
    json: async () => data
  } as Response;
}

beforeEach(() => {
  vi.stubEnv('VITE_API_BASE_URL', '/apps/knowledgeops-rag');
  globalThis.fetch = fetchMock;
  fetchMock.mockImplementation(async (url: RequestInfo | URL, init?: RequestInit) => {
    const path = String(url);
    if (path.endsWith('/api/documents')) {
      return jsonResponse([]);
    }
    if (path.endsWith('/api/settings') && init?.method === 'PUT') {
      return jsonResponse({
        ...defaultSettings,
        embedding_base_url: 'https://embedding.example.com/v1',
        embedding_model: 'embedding-next',
        embedding_dimensions: 768
      });
    }
    if (path.endsWith('/api/settings')) {
      return jsonResponse(defaultSettings);
    }
    if (path.endsWith('/api/ask')) {
      return jsonResponse(answer);
    }
    if (path.endsWith('/feedback')) {
      return jsonResponse({}, 204);
    }
    throw new Error(`Unexpected request: ${path}`);
  });
});

afterEach(() => {
  globalThis.fetch = originalFetch;
  vi.clearAllMocks();
});

describe('App', () => {
  it('builds and calls the API under the same-origin app path', async () => {
    vi.resetModules();
    vi.stubEnv('VITE_API_BASE_URL', '/apps/knowledgeops-rag');
    const apiModule = await import('./api');
    fetchMock.mockResolvedValueOnce(jsonResponse([]));

    await apiModule.listDocuments();

    expect(fetchMock).toHaveBeenCalledWith('/apps/knowledgeops-rag/api/documents', undefined);
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it('renders the KnowledgeOps dashboard shell', async () => {
    render(<App />);

    expect(screen.getByText('KnowledgeOps')).toBeInTheDocument();
    expect(screen.getByText('Engineering knowledge base')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Upload docs/i })).toBeInTheDocument();
    expect(await screen.findByText('api connected')).toBeInTheDocument();
  });

  it('switches the interface to Chinese and persists the selection', async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole('button', { name: '中文' }));

    expect(document.documentElement).toHaveAttribute('lang', 'zh');
    if (typeof window.localStorage.getItem === 'function') {
      expect(window.localStorage.getItem('knowledgeops-language')).toBe('zh');
    }
    expect(screen.getByText('工程知识库')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'English' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /上传文档/i })).toBeInTheDocument();
  });

  it('switches between document, source, and history workspaces', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    const navigation = screen.getByRole('navigation');

    await user.click(within(navigation).getByRole('button', { name: /Documents/i }));
    expect(screen.getByRole('heading', { name: /Document library/i })).toBeInTheDocument();

    await user.click(within(navigation).getByRole('button', { name: /Sources/i }));
    expect(screen.getByRole('heading', { name: /Sources/i })).toBeInTheDocument();

    await user.click(within(navigation).getByRole('button', { name: /History/i }));
    expect(screen.getByRole('heading', { name: /Session history/i })).toBeInTheDocument();
  });

  it('shows background indexing and recovers from a temporary polling failure', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    await user.click(
      within(screen.getByRole('navigation')).getByRole('button', { name: /Documents/i })
    );
    await user.upload(
      screen.getByLabelText(/Upload PDF, TXT, or Markdown/i),
      new File(['large document'], 'large-guide.txt', { type: 'text/plain' })
    );
    const queued = {
      id: 'queued-document',
      title: 'large-guide',
      file_name: 'large-guide.txt',
      file_type: 'txt',
      tags: [],
      status: 'processing',
      chunk_count: 0,
      storage_path: null
    };
    fetchMock
      .mockResolvedValueOnce(jsonResponse(queued, 202))
      .mockResolvedValueOnce(jsonResponse({ detail: 'document_library_unavailable' }, 503))
      .mockResolvedValueOnce(jsonResponse([{ ...queued, status: 'indexed', chunk_count: 2 }]));

    await user.click(screen.getByRole('button', { name: /^Index document$/i }));

    expect(await screen.findByText(/queued for background indexing/i)).toBeInTheDocument();
    expect(screen.getAllByText(/txt · 0 chunks · indexing/i).length).toBeGreaterThan(0);
    expect(
      (await screen.findAllByText(/txt · 2 chunks · indexed/i, {}, { timeout: 5500 })).length
    ).toBeGreaterThan(0);
  }, 7000);

  it('explains when document indexing is blocked by the embedding quota', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    await user.click(
      within(screen.getByRole('navigation')).getByRole('button', { name: /Documents/i })
    );
    await user.upload(
      screen.getByLabelText(/Upload PDF, TXT, or Markdown/i),
      new File(['embedding test'], 'embedding-test.txt', { type: 'text/plain' })
    );
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: 'embedding_quota_exhausted' }, 503)
    );

    await user.click(screen.getByRole('button', { name: /^Index document$/i }));

    expect(
      await screen.findByText(/Embedding account quota is exhausted/i)
    ).toBeInTheDocument();
    expect(screen.queryByText('embedding_quota_exhausted')).not.toBeInTheDocument();
  });

  it('explains when embedding requests remain rate limited', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    await user.click(
      within(screen.getByRole('navigation')).getByRole('button', { name: /Documents/i })
    );
    await user.upload(
      screen.getByLabelText(/Upload PDF, TXT, or Markdown/i),
      new File(['embedding test'], 'embedding-test.txt', { type: 'text/plain' })
    );
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: 'embedding_rate_limit_or_quota' }, 503)
    );

    await user.click(screen.getByRole('button', { name: /^Index document$/i }));

    expect(
      await screen.findByText(/Embedding provider is still rate limiting requests/i)
    ).toBeInTheDocument();
    expect(screen.queryByText('embedding_rate_limit_or_quota')).not.toBeInTheDocument();
  });

  it('loads and switches to the settings workspace', async () => {
    const user = userEvent.setup();
    render(<App />);
    const navigation = screen.getByRole('navigation');

    await user.click(within(navigation).getByRole('button', { name: /Settings/i }));
    expect(await screen.findByRole('heading', { name: /Runtime model settings/i })).toBeInTheDocument();
    expect(screen.getByDisplayValue('text-embedding-v3')).toBeInTheDocument();
    expect(screen.getByDisplayValue('deepseek-V4-flash')).toBeInTheDocument();
  });

  it('saves runtime settings and warns when embedding settings change', async () => {
    const user = userEvent.setup();
    render(<App />);
    const navigation = screen.getByRole('navigation');

    await user.click(within(navigation).getByRole('button', { name: /Settings/i }));
    const modelInput = await screen.findByDisplayValue('text-embedding-v3');
    await user.clear(modelInput);
    await user.type(modelInput, 'embedding-next');
    await user.type(screen.getByLabelText('Admin password'), 'test-password');

    await user.click(screen.getByRole('button', { name: /Save settings/i }));

    expect(fetchMock).toHaveBeenCalledWith(
      '/apps/knowledgeops-rag/api/settings',
      expect.objectContaining({
        method: 'PUT',
        headers: expect.objectContaining({ 'X-Settings-Password': 'test-password' })
      })
    );
    expect(await screen.findByText(/settings updated; reindex documents/i)).toBeInTheDocument();
    expect(screen.getByDisplayValue('embedding-next')).toBeInTheDocument();
  });

  it('stores successful answers in session history', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    const navigation = screen.getByRole('navigation');

    await user.type(screen.getByLabelText('Ask a technical question'), 'How should we recover?');
    await user.click(screen.getByRole('button', { name: /^Ask$/i }));
    expect(await screen.findByText(/Restart the Render service/i)).toBeInTheDocument();

    await user.click(within(navigation).getByRole('button', { name: /History/i }));

    expect(screen.getByText(/Restart the Render service/i)).toBeInTheDocument();
    expect(screen.getByText(/How should we recover\?/i)).toBeInTheDocument();
  });
});


describe('answer quality', () => {
  it('does not present initial sample citations as retrieved evidence', async () => {
    render(<App />);
    await screen.findByText('api connected');
    expect(screen.queryByText('Render Deploy Runbook')).not.toBeInTheDocument();
  });

  it('shows citation-validation limits and numbered evidence for grounded answers', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    await user.type(screen.getByLabelText('Ask a technical question'), 'How should we recover?');
    await user.click(screen.getByRole('button', { name: /^Ask$/i }));
    expect(await screen.findByText('Source IDs and quotes checked')).toBeInTheDocument();
    expect(screen.getByText(/does not guarantee factual correctness/i)).toBeInTheDocument();
    expect(screen.getByText('[S1] Render Deploy Runbook')).toBeInTheDocument();
  });

  it('shows service failures and does not add them to answer history', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: 'rag_service_unavailable' }, 503));
    await user.type(screen.getByLabelText('Ask a technical question'), 'How should we recover?');
    await user.click(screen.getByRole('button', { name: /^Ask$/i }));
    expect(await screen.findByText('Answer service unavailable. Please try again later.')).toBeInTheDocument();
    expect(screen.queryByText('demo mode')).not.toBeInTheDocument();
    await user.click(within(screen.getByRole('navigation')).getByRole('button', { name: /History/i }));
    expect(screen.getByText('No session history')).toBeInTheDocument();
  });

  it('submits an answer feedback record with the trace id', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    await user.type(screen.getByLabelText('Ask a technical question'), 'How should we recover?');
    await user.click(screen.getByRole('button', { name: /^Ask$/i }));
    await screen.findByText(/Restart the Render service/i);
    await user.click(screen.getByRole('button', { name: 'Helpful' }));
    expect(fetchMock).toHaveBeenCalledWith(
      '/apps/knowledgeops-rag/api/answers/quality-trace/feedback',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ helpful: true, reason: 'correct' })
      })
    );
    expect(await screen.findByText('Feedback saved')).toBeInTheDocument();
  });

  it('labels insufficient evidence without an answer-generated status', async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByText('api connected');
    fetchMock.mockResolvedValueOnce(jsonResponse({ answer: 'Sources are insufficient.', citations: [],
      status: 'insufficient_evidence', claims: [], validation: 'insufficient_evidence' }));
    await user.type(screen.getByLabelText('Ask a technical question'), 'What is next year revenue?');
    await user.click(screen.getByRole('button', { name: /^Ask$/i }));
    expect(await screen.findAllByText('Insufficient evidence')).not.toHaveLength(0);
    expect(screen.queryByText('answer generated')).not.toBeInTheDocument();
  });
});
