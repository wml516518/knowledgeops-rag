import {
  Database,
  FileText,
  Globe,
  History,
  MessageSquare,
  RefreshCw,
  RotateCcw,
  Search,
  Settings,
  Upload
} from 'lucide-react';
import { FormEvent, useEffect, useMemo, useState } from 'react';
import { askQuestion, submitFeedback, deleteDocument, getRuntimeSettings, listDocuments, resetDemoData, updateRuntimeSettings, uploadDocument } from './api';
import type { AskResponse, DocumentSummary, RuntimeSettings } from './types';

type WorkspaceView = 'ask' | 'documents' | 'sources' | 'history' | 'settings';

type AppLanguage = 'zh' | 'en';

type HistoryEntry = {
  id: string;
  question: string;
  response: AskResponse;
  createdAt: string;
};

const defaultRuntimeSettings: RuntimeSettings = {
  embedding_base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  embedding_model: 'text-embedding-v3',
  embedding_dimensions: 1024,
  chat_base_url: 'https://api.deepseek.com',
  chat_model: 'deepseek-V4-flash'
};

const views: Array<{
  id: WorkspaceView;
  icon: typeof MessageSquare;
}> = [
  { id: 'ask', icon: MessageSquare },
  { id: 'documents', icon: FileText },
  { id: 'sources', icon: Database },
  { id: 'history', icon: History },
  { id: 'settings', icon: Settings }
];

const translations = {
  zh: {
    referencesChecked: '来源与原文引句已校验',
    validationLimit: '这表示引用存在于检索原文中，不能保证结论完全正确，请核对证据。',
    insufficientEvidence: '资料不足，暂不作答',
    serviceUnavailable: '问答服务暂不可用，请稍后重试。',
    libraryUnavailable: '文档库暂不可用，未加载示例数据。',
    embeddingQuotaExhausted: 'Embedding 账户额度已用尽，请在模型服务商控制台充值，或更换可用的 Embedding API。',
    embeddingRateLimited: 'Embedding 服务持续限流。请稍后重试；若反复出现，请降低并发或更换 Embedding API。',
    helpful: '有帮助',
    notHelpful: '回答有误',
    feedbackSaved: '反馈已保存',
    feedbackFailed: '反馈保存失败，请重试',
    feedbackReason: '问题类型',
    wrongAnswer: '回答不准确',
    missingContext: '缺少相关资料',
    wrongSource: '引用不相关',
    similarityHint: '语义相似度不是答案准确率。',

    answerGenerated: '已生成回答',
    apiConnected: 'API 已连接',
    questionFailed: '问题处理失败',
    answerPreview: '回答预览',
    answerPlaceholder: '输入问题后获取基于知识库的答案。',
    ask: '提问',
    askAgain: '再问一次',
    asking: '提问中',
    askTitle: '查询部署、API 与故障处理文档。',
    chatBaseUrl: '聊天模型 Base URL',
    chatModel: '聊天模型',
    chunkLabel: '块',
    chunks: '块数',
    clear: '清空',
    deleteFailed: '删除失败',
    dashboardSubtitle: '技术 RAG 工作区',
    databaseDimensions: '当前数据库向量使用 1024 维。',
    delete: '删除',
    deleteConfirm: '删除该文档及其已索引的分块吗？',
    adminPassword: '管理员口令',
    adminPasswordHint: '口令由后端验证，保存成功后会自动清空。',
    adminVerification: '管理员验证',
    chatModelTitle: '聊天模型',
    reindexTitle: '修改 Embedding 后需重建索引',
    reindexWarning: '现有向量使用上一次的 Embedding 模型和维度。修改任一项后，请先删除旧文档，再重新上传并索引，之后才能继续提问。',
    vectorEmbedding: '向量数据库 Embedding',
    documentDeleted: '文档已删除',
    documentIndexed: '文档已索引',
    indexingQueued: '文档已提交，后台索引中',
    processing: '索引中',
    indexed: '已索引',
    failed: '索引失败',
    documents: '文档',
    embeddingBaseUrl: 'Embedding Base URL',
    embeddingDimensions: 'Embedding 维度',
    embeddingLabel: 'Embedding',
    embeddingModel: 'Embedding 模型',
    engineeringKnowledge: '工程知识库',
    groundEvidence: '依据溯源',
    history: '历史',
    historyRestored: '历史已恢复',
    indexDocument: '索引文档',
    indexing: '索引中',
    indexedDocuments: '已索引文档',
    documentLibrary: '文档库',
    matchLabel: '匹配',
    retrievedSources: '已检索来源分块',
    sessionHistory: '会话历史',
    knowledgeOperations: '知识库运维',
    languageName: '中文',
    latestSources: '最新来源',
    manageDocuments: '管理文档',
    noAnswers: '暂无会话记录',
    noAnswersHint: '成功生成的回答会保存在当前浏览器会话中，方便快速回看。',
    noDocuments: '暂无已索引文档',
    noDocumentsHint: '上传 PDF、TXT 或 Markdown 文件，构建可检索的知识库。',
    noSources: '暂无检索来源',
    noSourcesHint: '提出问题后，系统会从已索引文档中检索匹配的分块。',
    questionTrail: '提问轨迹',
    questionLabel: '输入技术问题',
    questionPlaceholder: 'Render API 构建后部署失败时，应该如何恢复？',
    recentAnswers: '最近回答',
    recentDocuments: '最近文档',
    refresh: '刷新',
    reopen: '重新打开',
    reset: '重置',
    resetConfirm: '重置所有演示文档、分块和聊天记录吗？',
    resetDemoData: '演示数据已重置。上传文档，或针对示例运维文档提问。',
    resetFailed: '重置失败',
    resetStatus: '演示已重置',
    runtimeOperations: '运行时配置',
    runtimeSettings: '运行时模型设置。',
    saveSettings: '保存设置',
    saveFailed: '设置更新失败',
    saveOriginalFile: '保存原始文件',
    settings: '设置',
    settingsUpdated: '设置已更新',
    settingsUpdatedReindex: '设置已更新；请重建文档索引',
    sources: '来源',
    status: '状态',
    syncDocuments: '正在同步文档',
    tags: '标签',
    testingAndSaving: '验证并保存',
    untagged: '未标记',
    uploadDocument: '上传 PDF、TXT 或 Markdown',
    uploadDocs: '上传文档',
    uploadFailed: '上传失败',
    views: {
      ask: '问答工作区',
      documents: '文档',
      history: '历史',
      settings: '设置',
      sources: '来源'
    },
    workspaceSnapshot: '工作区概览',
    savedAnswers: '已保存回答',
    activeCitations: '当前引用'
  },
  en: {
    referencesChecked: 'Source IDs and quotes checked',
    validationLimit: 'This checks references against retrieved text; it does not guarantee factual correctness. Review the evidence.',
    insufficientEvidence: 'Insufficient evidence',
    serviceUnavailable: 'Answer service unavailable. Please try again later.',
    libraryUnavailable: 'Document library unavailable. Sample data has not been loaded.',
    embeddingQuotaExhausted: 'Embedding account quota is exhausted. Recharge the embedding provider or switch to a usable Embedding API.',
    embeddingRateLimited: 'Embedding provider is still rate limiting requests. Retry later, lower concurrency, or switch to another Embedding API.',
    helpful: 'Helpful',
    notHelpful: 'Incorrect answer',
    feedbackSaved: 'Feedback saved',
    feedbackFailed: 'Could not save feedback. Please retry.',
    feedbackReason: 'Issue type',
    wrongAnswer: 'Incorrect answer',
    missingContext: 'Missing context',
    wrongSource: 'Irrelevant sources',
    similarityHint: 'Semantic similarity is not answer accuracy.',

    answerGenerated: 'answer generated',
    apiConnected: 'api connected',
    questionFailed: 'Question failed.',
    answerPreview: 'Answer preview',
    answerPlaceholder: 'Ask a question to retrieve relevant runbook chunks and generate a grounded answer.',
    ask: 'Ask',
    askAgain: 'Ask again',
    asking: 'Asking',
    askTitle: 'Ask deployment, API, and incident docs.',
    chatBaseUrl: 'Chat base URL',
    chatModel: 'Chat model',
    chunkLabel: 'chunk',
    chunks: 'chunks',
    clear: 'Clear',
    deleteFailed: 'delete failed',
    dashboardSubtitle: 'Technical RAG Workspace',
    databaseDimensions: 'Database vectors currently use 1024 dimensions.',
    delete: 'Delete',
    deleteConfirm: 'Delete this document and its indexed chunks?',
    adminPassword: 'Admin password',
    adminPasswordHint: 'The password is checked by the backend and is cleared after a successful save.',
    adminVerification: 'Admin verification',
    chatModelTitle: 'Chat model',
    reindexTitle: 'Embedding changes require reindexing',
    reindexWarning: 'Existing vectors use the previous embedding model and dimensions. After changing either value, delete and upload documents again before asking new questions.',
    vectorEmbedding: 'Vector database embedding',
    documentDeleted: 'document deleted',
    documentIndexed: 'document indexed',
    indexingQueued: 'document queued for background indexing',
    processing: 'indexing',
    indexed: 'indexed',
    failed: 'indexing failed',
    documents: 'documents',
    embeddingBaseUrl: 'Embedding base URL',
    embeddingDimensions: 'Embedding dimensions',
    embeddingLabel: 'embedding',
    embeddingModel: 'Embedding model',
    engineeringKnowledge: 'Engineering knowledge base',
    groundEvidence: 'Grounding evidence',
    history: 'History',
    historyRestored: 'history restored',
    indexDocument: 'Index document',
    indexing: 'Indexing',
    indexedDocuments: 'indexed documents',
    documentLibrary: 'Document library',
    matchLabel: 'match',
    retrievedSources: 'Retrieved source chunks',
    sessionHistory: 'Session history',
    knowledgeOperations: 'Knowledge base operations',
    languageName: 'English',
    latestSources: 'Latest sources',
    manageDocuments: 'Manage documents',
    noAnswers: 'No session history',
    noAnswersHint: 'Successful answers will appear here for quick review during this browser session.',
    noDocuments: 'No indexed documents',
    noDocumentsHint: 'Upload a PDF, TXT, or Markdown file to build a searchable knowledge base.',
    noSources: 'No sources yet',
    noSourcesHint: 'Ask a question to retrieve matching chunks from your indexed documents.',
    questionTrail: 'Question trail',
    questionLabel: 'Ask a technical question',
    questionPlaceholder: 'How should we recover when the Render API deployment fails after build?',
    recentAnswers: 'Recent answers',
    recentDocuments: 'Recent documents',
    refresh: 'Refresh',
    reopen: 'Reopen',
    reset: 'Reset',
    resetConfirm: 'Reset all demo documents, chunks, and chat history?',
    resetDemoData: 'Demo data reset. Upload documents or ask against the sample runbooks.',
    resetFailed: 'reset failed',
    resetStatus: 'demo reset',
    runtimeOperations: 'Runtime operations',
    runtimeSettings: 'Runtime model settings.',
    saveSettings: 'Save settings',
    saveFailed: 'settings update failed',
    saveOriginalFile: 'Save original file',
    settings: 'Settings',
    settingsUpdated: 'settings updated',
    settingsUpdatedReindex: 'settings updated; reindex documents',
    sources: 'Sources',
    status: 'status',
    syncDocuments: 'syncing documents',
    tags: 'Tags',
    testingAndSaving: 'Testing and saving',
    untagged: 'untagged',
    uploadDocument: 'Upload PDF, TXT, or Markdown',
    uploadDocs: 'Upload docs',
    uploadFailed: 'upload failed',
    views: {
      ask: 'Ask workspace',
      documents: 'Documents',
      history: 'History',
      settings: 'Settings',
      sources: 'Sources'
    },
    workspaceSnapshot: 'Workspace snapshot',
    savedAnswers: 'saved answers',
    activeCitations: 'active citations'
  }
} as const;

function App() {
  const [language, setLanguage] = useState<AppLanguage>(() => {
    const storage = typeof window.localStorage.getItem === 'function' ? window.localStorage : null;
    const savedLanguage = storage?.getItem('knowledgeops-language');
    return savedLanguage === 'zh' ? 'zh' : 'en';
  });
  const [activeView, setActiveView] = useState<WorkspaceView>('ask');
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState<AskResponse>({
    answer: '',
    citations: []
  });
  const [status, setStatus] = useState('');
  const [answerFailed, setAnswerFailed] = useState(false);
  const [feedbackState, setFeedbackState] = useState<'idle' | 'saving' | 'saved' | 'failed'>('idle');
  const [feedbackReason, setFeedbackReason] = useState('incorrect_answer');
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

  const copy = translations[language];

  useEffect(() => {
    document.documentElement.lang = language;
    const storage = typeof window.localStorage.setItem === 'function' ? window.localStorage : null;
    storage?.setItem('knowledgeops-language', language);
  }, [language]);

  async function refreshDocuments() {
    setStatus(copy.syncDocuments);
    try {
      const items = await listDocuments();
      setDocuments(items.length ? items : []);
      setStatus(copy.apiConnected);
    } catch {
      setDocuments([]);
      setStatus(copy.libraryUnavailable);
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

  useEffect(() => {
    if (!documents.some((document) => document.status === 'processing')) return;
    let cancelled = false;
    let timer: number;
    async function poll() {
      try {
        const items = await listDocuments();
        if (!cancelled) setDocuments(items);
      } catch {
        // Keep the current list visible and retry after a temporary failure.
        if (!cancelled) timer = window.setTimeout(poll, 2000);
      }
    }
    timer = window.setTimeout(poll, 2000);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [documents]);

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
    return {
      docs: documents.filter((item) => item.status === 'indexed').length,
      chunks: chunkCount,
      sessions: historyEntries.length
    };
  }, [documents, historyEntries]);

  async function handleAsk(event: FormEvent) {
    event.preventDefault();
    if (!question.trim() || isAsking) return;
    const prompt = question.trim();
    setIsAsking(true);
    setAnswerFailed(false);
    setFeedbackState('idle');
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
      setStatus(response.status === 'insufficient_evidence' ? copy.insufficientEvidence : copy.answerGenerated);
    } catch (error) {
      setAnswer({
        answer: copy.serviceUnavailable,
        citations: []
      });
      setAnswerFailed(true);
      setStatus(copy.questionFailed);
    } finally {
      setIsAsking(false);
    }
  }

  async function sendFeedback(helpful: boolean) {
    if (!answer.trace_id) return;
    setFeedbackState('saving');
    try {
      await submitFeedback(answer.trace_id, helpful, helpful ? 'correct' : feedbackReason);
      setFeedbackState('saved');
    } catch {
      setFeedbackState('failed');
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
      setStatus(document.status === 'processing' ? copy.indexingQueued : copy.documentIndexed);
      setActiveView('documents');
    } catch (error) {
      const message = error instanceof Error ? error.message : copy.uploadFailed;
      const translatedMessage = {
        embedding_quota_exhausted: copy.embeddingQuotaExhausted,
        embedding_rate_limit_or_quota: copy.embeddingRateLimited
      }[message];
      setStatus(translatedMessage ?? message);
    } finally {
      setIsUploading(false);
    }
  }

  async function handleDeleteDocument(documentId: string) {
    const confirmed = window.confirm(copy.deleteConfirm);
    if (!confirmed) return;
    try {
      await deleteDocument(documentId);
      setDocuments((current) => current.filter((document) => document.id !== documentId));
      setStatus(copy.documentDeleted);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : copy.deleteFailed);
    }
  }

  async function handleResetDemo() {
    const confirmed = window.confirm(copy.resetConfirm);
    if (!confirmed) return;
    try {
      await resetDemoData();
      setDocuments([]);
      setAnswer({
        answer: copy.resetDemoData,
        citations: []
      });
      setHistoryEntries([]);
      setStatus(copy.resetStatus);
      setActiveView('documents');
    } catch (error) {
      setStatus(error instanceof Error ? error.message : copy.resetFailed);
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
      setStatus(embeddingChanged ? copy.settingsUpdatedReindex : copy.settingsUpdated);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : copy.saveFailed);
    } finally {
      setIsSavingSettings(false);
    }
  }

  function restoreHistory(entry: HistoryEntry) {
    setAnswerFailed(false);
    setFeedbackState('idle');
    setQuestion(entry.question);
    setAnswer(entry.response);
    setActiveView('ask');
    setStatus(copy.historyRestored);
  }

  function renderUploadForm() {
    return (
      <section className="upload-card" id="upload">
        <form onSubmit={handleUpload}>
          <div>
            <label htmlFor="document-file">{copy.uploadDocument}</label>
            <input
              id="document-file"
              type="file"
              accept=".pdf,.txt,.md,.markdown"
              onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
            />
          </div>
          <div>
            <label htmlFor="document-tags">{copy.tags}</label>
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
            {copy.saveOriginalFile}
          </label>
          <button type="submit" disabled={!selectedFile || isUploading}>
            <Upload size={16} /> {isUploading ? copy.indexing : copy.indexDocument}
          </button>
        </form>
      </section>
    );
  }

  function renderSettings() {
    return (
      <section className="settings-card" aria-label={copy.runtimeSettings}>
        <form onSubmit={handleSaveSettings}>
          <div className="settings-warning">
            <strong>{copy.reindexTitle}</strong>
            <p>{copy.reindexWarning}</p>
          </div>
          <fieldset>
            <legend>{copy.vectorEmbedding}</legend>
            <label htmlFor="embedding-base-url">{copy.embeddingBaseUrl}</label>
            <input
              id="embedding-base-url"
              value={runtimeForm.embedding_base_url}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, embedding_base_url: event.target.value })}
            />
            <label htmlFor="embedding-model">{copy.embeddingModel}</label>
            <input
              id="embedding-model"
              value={runtimeForm.embedding_model}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, embedding_model: event.target.value })}
            />
            <label htmlFor="embedding-dimensions">{copy.embeddingDimensions}</label>
            <input
              id="embedding-dimensions"
              type="number"
              min={128}
              max={10000}
              step={1}
              value={runtimeForm.embedding_dimensions}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, embedding_dimensions: Number(event.target.value) })}
            />
            <p>{copy.databaseDimensions}</p>
          </fieldset>
          <fieldset>
            <legend>{copy.chatModelTitle}</legend>
            <label htmlFor="chat-base-url">{copy.chatBaseUrl}</label>
            <input
              id="chat-base-url"
              value={runtimeForm.chat_base_url}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, chat_base_url: event.target.value })}
            />
            <label htmlFor="chat-model">{copy.chatModel}</label>
            <input
              id="chat-model"
              value={runtimeForm.chat_model}
              onChange={(event) => setRuntimeForm({ ...runtimeForm, chat_model: event.target.value })}
            />
          </fieldset>
          <fieldset>
            <legend>{copy.adminVerification}</legend>
            <label htmlFor="settings-password">{copy.adminPassword}</label>
            <input
              id="settings-password"
              type="password"
              autoComplete="current-password"
              value={settingsPassword}
              onChange={(event) => setSettingsPassword(event.target.value)}
            />
            <p>{copy.adminPasswordHint}</p>
          </fieldset>
          <button type="submit" disabled={!isSettingsFormValid || isLoadingSettings || isSavingSettings}>
            {isSavingSettings ? copy.testingAndSaving : copy.saveSettings}
          </button>
        </form>
      </section>
    );
  }

  function renderSources() {
    return (
      <section className="panel-grid" aria-label={copy.retrievedSources}>
        {answer.citations.length ? (
          answer.citations.map((citation, index) => (
            <article className="source-card" key={`${citation.document_id}-${citation.chunk_index}`}>
              <div>
                <strong>[S{index + 1}] {citation.document_title}</strong>
                <span>{Math.round(citation.similarity * 100)}% {copy.matchLabel} · {copy.chunkLabel} {citation.chunk_index}</span>
              </div>
              <p>{citation.content}</p>
            </article>
          ))
        ) : (
          <article className="empty-state">
            <strong>{copy.noSources}</strong>
            <p>{copy.noSourcesHint}</p>
          </article>
        )}
      </section>
    );
  }

  function renderDocuments() {
    return (
      <section className="panel-grid" aria-label={copy.documentLibrary}>
        {documents.length ? (
          documents.map((document) => (
            <article className="document-card" key={document.id}>
              <div>
                <strong>{document.title}</strong>
                <span>
                  {document.file_type} · {document.chunk_count} {copy.chunks} ·{' '}
                  {document.status === 'processing'
                    ? copy.processing
                    : document.status === 'indexed'
                      ? copy.indexed
                      : document.status === 'failed'
                        ? copy.failed
                        : document.status}
                </span>
              </div>
              <div className="tag-row">
                {document.tags.length ? document.tags.map((tag) => <span key={tag}>{tag}</span>) : <span>{copy.untagged}</span>}
              </div>
              <button type="button" onClick={() => handleDeleteDocument(document.id)}>
                {copy.delete}
              </button>
            </article>
          ))
        ) : (
          <article className="empty-state">
            <strong>{copy.noDocuments}</strong>
            <p>{copy.noDocumentsHint}</p>
          </article>
        )}
      </section>
    );
  }

  function renderHistory() {
    return (
      <section className="panel-grid" aria-label={copy.sessionHistory}>
        {historyEntries.length ? (
          historyEntries.map((entry) => (
            <article className="history-card" key={entry.id}>
              <span>{entry.createdAt}</span>
              <strong>{entry.question}</strong>
              <p>{entry.response.answer}</p>
              <button type="button" onClick={() => restoreHistory(entry)}>
                {copy.reopen}
              </button>
            </article>
          ))
        ) : (
          <article className="empty-state">
            <strong>{copy.noAnswers}</strong>
            <p>{copy.noAnswersHint}</p>
          </article>
        )}
      </section>
    );
  }

  const viewTitle = {
    ask: copy.askTitle,
    documents: copy.documentLibrary,
    sources: copy.sources,
    history: copy.sessionHistory,
    settings: copy.runtimeSettings
  }[activeView];

  const viewEyebrow = {
    ask: copy.engineeringKnowledge,
    documents: copy.knowledgeOperations,
    sources: copy.groundEvidence,
    history: copy.questionTrail,
    settings: copy.runtimeOperations
  }[activeView];

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div>
          <strong>KnowledgeOps</strong>
          <span>{copy.dashboardSubtitle}</span>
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
                <Icon size={16} /> {copy.views[view.id]}
              </button>
            );
          })}
        </nav>
        <p>Netlify · Render · Supabase · DashScope</p>
        <button className="language-switch" type="button" onClick={() => setLanguage(language === 'zh' ? 'en' : 'zh')}>
          <Globe size={15} /> {language === 'zh' ? 'English' : '中文'}
        </button>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p>{viewEyebrow}</p>
            <h1>{viewTitle}</h1>
          </div>
          <button className="upload-link" type="button" onClick={() => setActiveView('documents')}>
            <Upload size={17} /> {copy.uploadDocs}
          </button>
        </header>

        {activeView === 'ask' && (
          <>
            <section className="ask-card" id="ask">
              <form onSubmit={handleAsk}>
                <label htmlFor="question">{copy.questionLabel}</label>
                <textarea
                  id="question"
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  placeholder={copy.questionPlaceholder}
                />
                <button type="submit" disabled={isAsking}>
                  <Search size={17} /> {isAsking ? copy.asking : copy.ask}
                </button>
              </form>
            </section>

            <section className="answer-card">
              <p>{copy.answerPreview}</p>
              {answer.status === 'grounded' && answer.validation === 'references_and_quotes_checked' && (
                <div className="quality-note"><strong>{copy.referencesChecked}</strong><p>{copy.validationLimit}</p></div>
              )}
              {answer.status === 'insufficient_evidence' && <strong>{copy.insufficientEvidence}</strong>}
              <article role={answerFailed ? 'alert' : undefined} style={{ whiteSpace: 'pre-wrap' }}>{answer.answer || copy.answerPlaceholder}</article>
              {answer.claims && answer.claims.length > 0 && (
                <details className="evidence-details">
                  <summary>{copy.groundEvidence}</summary>
                  {answer.claims.map((claim, index) => <div key={index}>
                    <p>{claim.text}</p><blockquote>{claim.evidence_quote}</blockquote>
                  </div>)}
                  <p>{copy.similarityHint}</p>
                </details>
              )}
              {answer.trace_id && !answerFailed && (
                <div className="feedback-row">
                  <label>{copy.feedbackReason}<select aria-label={copy.feedbackReason} value={feedbackReason}
                    onChange={(event) => setFeedbackReason(event.target.value)}>
                    <option value="incorrect_answer">{copy.wrongAnswer}</option>
                    <option value="missing_context">{copy.missingContext}</option>
                    <option value="wrong_source">{copy.wrongSource}</option>
                  </select></label>
                  <button type="button" disabled={feedbackState === 'saving' || feedbackState === 'saved'} onClick={() => sendFeedback(true)}>{copy.helpful}</button>
                  <button type="button" disabled={feedbackState === 'saving' || feedbackState === 'saved'} onClick={() => sendFeedback(false)}>{copy.notHelpful}</button>
                  {feedbackState === 'saved' && <span role="status">{copy.feedbackSaved}</span>}
                  {feedbackState === 'failed' && <span role="alert">{copy.feedbackFailed}</span>}
                </div>
              )}
            </section>
          </>
        )}

        {activeView === 'documents' && (
          <>
            {renderUploadForm()}
            <div className="section-toolbar">
              <h2>{copy.manageDocuments}</h2>
              <div>
                <button type="button" onClick={refreshDocuments}>
                  <RefreshCw size={15} /> {copy.refresh}
                </button>
                <button type="button" onClick={handleResetDemo}>
                  <RotateCcw size={15} /> {copy.reset}
                </button>
              </div>
            </div>
            {renderDocuments()}
          </>
        )}

        {activeView === 'sources' && (
          <>
            <div className="section-toolbar">
              <h2>{copy.groundEvidence}</h2>
              <button type="button" onClick={() => setActiveView('ask')}>
                <MessageSquare size={15} /> {copy.askAgain}
              </button>
            </div>
            {renderSources()}
          </>
        )}

        {activeView === 'settings' && renderSettings()}

        {activeView === 'history' && (
          <>
            <div className="section-toolbar">
              <h2>{copy.recentAnswers}</h2>
              <button type="button" onClick={() => setHistoryEntries([])} disabled={!historyEntries.length}>
                {copy.clear}
              </button>
            </div>
            {renderHistory()}
          </>
        )}

        <section className="metrics">
          <div>
            <strong>{metrics.docs}</strong>
            <span>{copy.documents}</span>
          </div>
          <div>
            <strong>{metrics.chunks}</strong>
            <span>{copy.chunks}</span>
          </div>
          <div>
            <strong>{status}</strong>
            <span>{copy.status}</span>
          </div>
          <div>
            <strong>{metrics.sessions}</strong>
            <span>{copy.savedAnswers}</span>
          </div>
        </section>
      </section>

      <aside className="right-panel">
        <section>
          <p>{copy.workspaceSnapshot}</p>
          <div className="snapshot-list">
            <button type="button" onClick={() => setActiveView('documents')}>
              <strong>{metrics.docs}</strong>
              <span>{copy.indexedDocuments}</span>
            </button>
            <button type="button" onClick={() => setActiveView('sources')}>
              <strong>{answer.citations.length}</strong>
              <span>{copy.activeCitations}</span>
            </button>
            <button type="button" onClick={() => setActiveView('history')}>
              <strong>{historyEntries.length}</strong>
              <span>{copy.savedAnswers}</span>
            </button>
            <button type="button" onClick={() => setActiveView('settings')}>
              <strong>{runtimeSettings.embedding_model}</strong>
              <span>{copy.embeddingLabel} · {runtimeSettings.embedding_dimensions}d</span>
            </button>
            <button type="button" onClick={() => setActiveView('settings')}>
              <strong>{runtimeSettings.chat_model}</strong>
              <span>{copy.chatModel}</span>
            </button>
          </div>
        </section>

        <section>
          <p>{copy.latestSources}</p>
          {renderSources()}
        </section>

        <section>
          <p>{copy.recentDocuments}</p>
          {renderDocuments()}
        </section>
      </aside>
    </main>
  );
}

export default App;
