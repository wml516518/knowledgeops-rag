import {
  Database,
  FileText,
  History,
  MessageSquare,
  RefreshCw,
  RotateCcw,
  Search,
  Settings,
  Upload
} from 'lucide-react';
import { FormEvent, useEffect, useMemo, useState } from 'react';
import { askQuestion, deleteDocument, getRuntimeSettings, listDocuments, resetDemoData, updateRuntimeSettings, uploadDocument } from './api';
import { fallbackCitations, fallbackDocuments } from './mockData';
import type { AskResponse, DocumentSummary, RuntimeSettings } from './types';

type WorkspaceView = 'ask' | 'documents' | 'sources' | 'history' | 'settings';

type HistoryEntry = {
  id: string;
  question: string;
  response: AskResponse;
  createdAt: string;
};

const defaultRuntimeSettings: RuntimeSettings = {
  embedding_base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  embedding_model: 'text-embedding-v4',
  embedding_dimensions: 1024,
  chat_base_url: 'https://api.deepseek.com',
  chat_model: 'deepseek-V4-flash'
};

const views: Array<{
  id: WorkspaceView;
  label: string;
  icon: typeof MessageSquare;
}> = [
  { id: 'ask', label: 'Ask workspace', icon: MessageSquare },
  { id: 'documents', label: 'Documents', icon: FileText },
  { id: 'sources', label: 'Sources', icon: Database },
  { id: 'history', label: 'History', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings }
];

function App() {
  const [activeView, setActiveView] = useState<WorkspaceView>('ask');
  const [documents, setDocuments] = useState<DocumentSummary[]>(fallbackDocuments);
  const [question, setQuestion] = useState(
    'How should we recover when the Render API deployment fails after build?'
  );
  const [answer, setAnswer] = useState<AskResponse>({
    answer: 'Ask a question to retrieve relevant runbook chunks and generate a grounded answer.',
    citations: fallbackCitations
  });
  const [status, setStatus] = useState('demo mode');
  const [isAsking, setIsAsking] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadTags, setUploadTags] = useState('deploy, api');
  const [saveOriginal, setSaveOriginal] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [historyEntries, setHistoryEntries] = useState<HistoryEntry[]>([]);
  const [runtimeSettings, setRuntimeSettings] = useState<RuntimeSettings>(defaultRuntimeSettings);
  const [runtimeForm, setRuntimeForm] = useState<RuntimeSettings>(defaultRuntimeSettings);
  const [isLoadingSettings, setIsLoadingSettings] = useState(false);
  const [isSavingSettings, setIsSavingSettings] = useState(false);
  const [settingsPassword, setSettingsPassword] = useState('');

  async function refreshDocuments() {
    setStatus('syncing documents');
    try {
      const items = await listDocuments();
      setDocuments(items.length ? items : []);
      setStatus('api connected');
    } catch {
      setDocuments(fallbackDocuments);
      setStatus('demo mode');
    }
  }

  async function refreshRuntimeSettings() {
    setIsLoadingSettings(true);
    try {
      const settings = await getRuntimeSettings();
      setRuntimeSettings(settings);
      setRuntimeForm(settings);
    } catch {
      setRuntimeSettings((current) => current ?? defaultRuntimeSettings);
      setRuntimeForm((current) => current ?? defaultRuntimeSettings);
    } finally {
      setIsLoadingSettings(false);
    }
  }

  useEffect(() => {
    refreshDocuments().catch(() => undefined);
    refreshRuntimeSettings().catch(() => undefined);
  }, []);

  const isSettingsFormValid =
    settingsPassword.length > 0 &&
    runtimeForm.embedding_base_url.trim().length > 0 &&
    runtimeForm.embedding_model.trim().length > 0 &&
    runtimeForm.chat_base_url.trim().length > 0 &&
    runtimeForm.chat_model.trim().length > 0 &&
    Number.isInteger(runtimeForm.embedding_dimensions) &&
    runtimeForm.embedding_dimensions >= 128 &&
    runtimeForm.embedding_dimensions <= 10000;

  const metrics = useMemo(() => {
    const chunkCount = documents.reduce((sum, item) => sum + item.chunk_count, 0);
    return { docs: documents.length, chunks: chunkCount, sessions: historyEntries.length };
  }, [documents, historyEntries]);

  async function handleAsk(event: FormEvent) {
    event.preventDefault();
    if (!question.trim() || isAsking) return;
    const prompt = question.trim();
    setIsAsking(true);
    try {
      const response = await askQuestion(prompt);
      setAnswer(response);
      setHistoryEntries((current) => [
        {
          id: crypto.randomUUID(),
          question: prompt,
          response,
          createdAt: new Date().toLocaleString([], {
            month: 'short',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
          })
        },
        ...current
      ]);
      setStatus('answer generated');
    } catch (error) {
      setAnswer({
        answer: error instanceof Error ? error.message : 'Question failed.',
        citations: []
      });
      setStatus('demo mode');
    } finally {
      setIsAsking(false);
    }
  }

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    if (!selectedFile || isUploading) return;
    setIsUploading(true);
    try {
      const document = await uploadDocument(selectedFile, uploadTags, saveOriginal);
      setDocuments((current) => [document, ...current.filter((item) => item.id !== document.id)]);
      setSelectedFile(null);
      setStatus('document indexed');
      setActiveView('documents');
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'upload failed');
    } finally {
      setIsUploading(false);
    }
  }

  async function handleDeleteDocument(documentId: string) {
    const confirmed = window.confirm('Delete this document and its indexed chunks?');
    if (!confirmed) return;
    try {
      await deleteDocument(documentId);
      setDocuments((current) => current.filter((document) => document.id !== documentId));
      setStatus('document deleted');
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'delete failed');
    }
  }

  async function handleResetDemo() {
    const confirmed = window.confirm('Reset all demo documents, chunks, and chat history?');
    if (!confirmed) return;
    try {
      await resetDemoData();
      setDocuments(fallbackDocuments);
      setAnswer({
        answer: 'Demo data reset. Upload documents or ask against the sample runbooks.',
        citations: fallbackCitations
      });
      setHistoryEntries([]);
      setStatus('demo reset');
      setActiveView('documents');
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'reset failed');
    }
  }

  async function handleSaveSettings(event: FormEvent) {
    event.preventDefault();
    if (!isSettingsFormValid || isSavingSettings) return;
    const previous = runtimeSettings;
    setIsSavingSettings(true);
    try {
      const saved = await updateRuntimeSettings(runtimeForm, settingsPassword);
      setRuntimeSettings(saved);
      setRuntimeForm(saved);
      setSettingsPassword('');
      const embeddingChanged =
        saved.embedding_base_url !== previous.embedding_base_url ||
        saved.embedding_model !== previous.embedding_model ||
        saved.embedding_dimensions !== previous.embedding_dimensions;
      setStatus(embeddingChanged ? 'settings updated; reindex documents' : 'settings updated');
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'settings update failed');
    } finally {
      setIsSavingSettings(false);
    }
  }

  function restoreHistory(entry: HistoryEntry) {
    setQuestion(entry.question);
    setAnswer(entry.response);
    setActiveView('ask');
    setStatus('history restored');
  }

  function renderUploadForm() {
    return (
      <section className="upload-card" id="upload">
        <form onSubmit={handleUpload}>
          <div>
            <label htmlFor="document-file">Upload PDF, TXT, or Markdown</label>
            <input
              id="document-file"
              type="file"
              accept=".pdf,.txt,.md,.markdown"
              onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
            />
          </div>
          <div>
            <label htmlFor="document-tags">Tags</label>
            <input
              id="document-tags"
              value={uploadTags}
              onChange={(event) => setUploadTags(event.target.value)}
            />
          </div>
          <label className="storage-toggle">
            <input
              type="checkbox"
              checked={saveOriginal}
              onChange={(event) => setSaveOriginal(event.target.checked)}
            />
            Save original file
          </label>
          <button type="submit" disabled={!selectedFile || isUploading}>
            <Upload size={16} /> {isUploading ? 'Indexing' : 'Index document'}
          </button>
        </form>
      </section>
    );
  }

  function renderSettings() {
    return (
      <section className="settings-card" aria-label="Runtime model settings">
        <form onSubmit={handleSaveSettings}>
          <div className="settings-warning">
            <strong>Embedding changes require reindexing</strong>
            <p>
              Existing vectors use the previous embedding model and dimensions. After changing either value,
              delete and upload documents again before asking new questions.
            </p>
          </div>
          <fieldset>
            <legend>Vector database embedding</legend>
            <label htmlFor="embedding-base-url">Embedding base URL</label>
            <input
              id="embedding-base-url"
              value={runtimeForm.embedding_base_url}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, embedding_base_url: event.target.value })}
            />
            <label htmlFor="embedding-model">Embedding model</label>
            <input
              id="embedding-model"
              value={runtimeForm.embedding_model}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, embedding_model: event.target.value })}
            />
            <label htmlFor="embedding-dimensions">Embedding dimensions</label>
            <input
              id="embedding-dimensions"
              type="number"
              min={128}
              max={10000}
              step={1}
              value={runtimeForm.embedding_dimensions}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, embedding_dimensions: Number(event.target.value) })}
            />
            <p>Database vectors currently use 1024 dimensions.</p>
          </fieldset>
          <fieldset>
            <legend>Chat model</legend>
            <label htmlFor="chat-base-url">Chat base URL</label>
            <input
              id="chat-base-url"
              value={runtimeForm.chat_base_url}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, chat_base_url: event.target.value })}
            />
            <label htmlFor="chat-model">Chat model</label>
            <input
              id="chat-model"
              value={runtimeForm.chat_model}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, chat_model: event.target.value })}
            />
          </fieldset>
          <fieldset>
            <legend>Admin verification</legend>
            <label htmlFor="settings-password">Admin password</label>
            <input
              id="settings-password"
              type="password"
              autoComplete="current-password"
              value={settingsPassword}
              onChange={(event) => setSettingsPassword(event.target.value)}
            />
            <p>The password is checked by the backend and is cleared after a successful save.</p>
          </fieldset>
          <button type="submit" disabled={!isSettingsFormValid || isLoadingSettings || isSavingSettings}>
            {isSavingSettings ? 'Testing and saving' : 'Save settings'}
          </button>
        </form>
      </section>
    );
  }

  function renderSources() {
    return (
      <section className="panel-grid" aria-label="Retrieved source chunks">
        {answer.citations.length ? (
          answer.citations.map((citation) => (
            <article className="source-card" key={`${citation.document_id}-${citation.chunk_index}`}>
              <div>
                <strong>{citation.document_title}</strong>
                <span>{Math.round(citation.similarity * 100)}% match · chunk {citation.chunk_index}</span>
              </div>
              <p>{citation.content}</p>
            </article>
          ))
        ) : (
          <article className="empty-state">
            <strong>No sources yet</strong>
            <p>Ask a question to retrieve matching chunks from your indexed documents.</p>
          </article>
        )}
      </section>
    );
  }

  function renderDocuments() {
    return (
      <section className="panel-grid" aria-label="Document library">
        {documents.length ? (
          documents.map((document) => (
            <article className="document-card" key={document.id}>
              <div>
                <strong>{document.title}</strong>
                <span>{document.file_type} · {document.chunk_count} chunks · {document.status}</span>
              </div>
              <div className="tag-row">
                {document.tags.length ? document.tags.map((tag) => <span key={tag}>{tag}</span>) : <span>untagged</span>}
              </div>
              <button type="button" onClick={() => handleDeleteDocument(document.id)}>
                Delete
              </button>
            </article>
          ))
        ) : (
          <article className="empty-state">
            <strong>No indexed documents</strong>
            <p>Upload a PDF, TXT, or Markdown file to build a searchable knowledge base.</p>
          </article>
        )}
      </section>
    );
  }

  function renderHistory() {
    return (
      <section className="panel-grid" aria-label="Session history">
        {historyEntries.length ? (
          historyEntries.map((entry) => (
            <article className="history-card" key={entry.id}>
              <span>{entry.createdAt}</span>
              <strong>{entry.question}</strong>
              <p>{entry.response.answer}</p>
              <button type="button" onClick={() => restoreHistory(entry)}>
                Reopen
              </button>
            </article>
          ))
        ) : (
          <article className="empty-state">
            <strong>No session history</strong>
            <p>Successful answers will appear here for quick review during this browser session.</p>
          </article>
        )}
      </section>
    );
  }

  const viewTitle = {
    ask: 'Ask deployment, API, and incident docs.',
    documents: 'Document library',
    sources: 'Retrieved sources',
    history: 'Session history',
    settings: 'Runtime model settings.'
  }[activeView];

  const viewEyebrow = {
    ask: 'Engineering knowledge base',
    documents: 'Knowledge base operations',
    sources: 'Grounding evidence',
    history: 'Question trail',
    settings: 'Runtime operations'
  }[activeView];

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div>
          <strong>KnowledgeOps</strong>
          <span>Technical RAG Workspace</span>
        </div>
        <nav>
          {views.map((view) => {
            const Icon = view.icon;
            return (
              <button
                className={activeView === view.id ? 'active' : ''}
                key={view.id}
                type="button"
                onClick={() => setActiveView(view.id)}
              >
                <Icon size={16} /> {view.label}
              </button>
            );
          })}
        </nav>
        <p>Netlify · Render · Supabase · DashScope</p>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p>{viewEyebrow}</p>
            <h1>{viewTitle}</h1>
          </div>
          <button className="upload-link" type="button" onClick={() => setActiveView('documents')}>
            <Upload size={17} /> Upload docs
          </button>
        </header>

        {activeView === 'ask' && (
          <>
            <section className="ask-card" id="ask">
              <form onSubmit={handleAsk}>
                <label htmlFor="question">Ask a technical question</label>
                <textarea
                  id="question"
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                />
                <button type="submit" disabled={isAsking}>
                  <Search size={17} /> {isAsking ? 'Asking' : 'Ask'}
                </button>
              </form>
            </section>

            <section className="answer-card">
              <p>Answer preview</p>
              <article>{answer.answer}</article>
            </section>
          </>
        )}

        {activeView === 'documents' && (
          <>
            {renderUploadForm()}
            <div className="section-toolbar">
              <h2>Manage documents</h2>
              <div>
                <button type="button" onClick={refreshDocuments}>
                  <RefreshCw size={15} /> Refresh
                </button>
                <button type="button" onClick={handleResetDemo}>
                  <RotateCcw size={15} /> Reset
                </button>
              </div>
            </div>
            {renderDocuments()}
          </>
        )}

        {activeView === 'sources' && (
          <>
            <div className="section-toolbar">
              <h2>Source evidence</h2>
              <button type="button" onClick={() => setActiveView('ask')}>
                <MessageSquare size={15} /> Ask again
              </button>
            </div>
            {renderSources()}
          </>
        )}

        {activeView === 'settings' && renderSettings()}

        {activeView === 'history' && (
          <>
            <div className="section-toolbar">
              <h2>Recent answers</h2>
              <button type="button" onClick={() => setHistoryEntries([])} disabled={!historyEntries.length}>
                Clear
              </button>
            </div>
            {renderHistory()}
          </>
        )}

        <section className="metrics">
          <div>
            <strong>{metrics.docs}</strong>
            <span>documents</span>
          </div>
          <div>
            <strong>{metrics.chunks}</strong>
            <span>chunks</span>
          </div>
          <div>
            <strong>{status}</strong>
            <span>status</span>
          </div>
          <div>
            <strong>{metrics.sessions}</strong>
            <span>answers</span>
          </div>
        </section>
      </section>

      <aside className="right-panel">
        <section>
          <p>Workspace snapshot</p>
          <div className="snapshot-list">
            <button type="button" onClick={() => setActiveView('documents')}>
              <strong>{metrics.docs}</strong>
              <span>indexed documents</span>
            </button>
            <button type="button" onClick={() => setActiveView('sources')}>
              <strong>{answer.citations.length}</strong>
              <span>active citations</span>
            </button>
            <button type="button" onClick={() => setActiveView('history')}>
              <strong>{historyEntries.length}</strong>
              <span>saved answers</span>
            </button>
            <button type="button" onClick={() => setActiveView('settings')}>
              <strong>{runtimeSettings.embedding_model}</strong>
              <span>embedding · {runtimeSettings.embedding_dimensions}d</span>
            </button>
            <button type="button" onClick={() => setActiveView('settings')}>
              <strong>{runtimeSettings.chat_model}</strong>
              <span>chat model</span>
            </button>
          </div>
        </section>

        <section>
          <p>Latest sources</p>
          {renderSources()}
        </section>

        <section>
          <p>Recent documents</p>
          {renderDocuments()}
        </section>
      </aside>
    </main>
  );
}

export default App;
