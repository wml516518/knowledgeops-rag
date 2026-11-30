export type DocumentSummary = {
  id: string;
  title: string;
  file_name: string;
  file_type: string;
  tags: string[];
  status: string;
  chunk_count: number;
  storage_path?: string | null;
};

export type Citation = {
  chunk_id?: string;
  document_id: string;
  document_title: string;
  content: string;
  similarity: number;
  chunk_index: number;
};

export type RuntimeSettings = {
  embedding_base_url: string;
  embedding_model: string;
  embedding_dimensions: number;
  chat_base_url: string;
  chat_model: string;
};

export type AskResponse = {
  answer: string;
  citations: Citation[];
  status?: 'grounded' | 'insufficient_evidence';
  validation?: string;
  trace_id?: string;
  claims?: Array<{ text: string; source_ids: string[]; evidence_quote: string }>;

};
