/**
 * Talking to the ConstiChat backend (FastAPI).
 *
 * POST /chat answers with Server-Sent Events. The browser's EventSource only
 * does GET, so we read the stream ourselves: fetch() + response.body.
 */

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(
  /\/$/,
  "",
);

/** Off on the public site, where the backend refuses uploads and deletes. */
export const UPLOADS_ENABLED = process.env.NEXT_PUBLIC_UPLOADS_ENABLED !== "false";

/** One retrieved passage, as the `sources` event sends it. */
export type Source = {
  citation: string; // the label used in the answer, e.g. "Art. 27"
  article_no: string | null;
  article_title: string | null;
  part: string | null;
  doc_title: string | null;
  page: number | null;
  snippet: string;
  score: number;
};

export type DoneInfo = {
  latency_ms: number;
  cached: boolean;
  standalone_question: string;
};

export type ChatEvent =
  | { type: "token"; text: string }
  | { type: "sources"; sources: Source[] }
  | { type: "done"; info: DoneInfo };

export type ChatTurn = { role: "user" | "assistant"; content: string };

/** A failure the user should read: `status` 0 means the server was unreachable. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** fetch() against the backend, with "no connection" turned into a readable ApiError. */
async function send(path: string, init: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(`${API_URL}${path}`, init);
  } catch (error) {
    if (init.signal?.aborted) throw error; // the caller cancelled: not a failure
    throw new ApiError(
      0,
      API_URL.startsWith("/") // the deployed site: visitors can't start a backend
        ? "Can't reach ConstiChat. Check your internet connection and try again."
        : `Can't reach the ConstiChat server at ${API_URL}. Start the backend and try again.`,
    );
  }
}

/**
 * Ask a question and yield the answer as it streams in.
 * Throws ApiError for rate limits, server errors and network failures.
 */
export async function* streamChat(
  question: string,
  history: ChatTurn[],
  signal: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await send("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
    signal,
  });
  if (!response.ok || !response.body) {
    const tooLong = "That question couldn't be sent. Keep it under 2,000 characters.";
    throw new ApiError(response.status, await errorMessage(response, tooLong));
  }

  // SSE is text: events are separated by a blank line, and each event has
  // lines like "event: token" and "data: <json>". Lines starting with ":"
  // are keep-alive comments.
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replace(/\r\n/g, "\n");
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = parseEvent(block);
      if (event) yield event;
    }
  }
}

function parseEvent(block: string): ChatEvent | null {
  let name = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) name = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
  }
  if (data.length === 0) return null; // a keep-alive comment
  const payload = JSON.parse(data.join("\n"));
  switch (name) {
    case "token":
      return { type: "token", text: payload };
    case "sources":
      return { type: "sources", sources: payload };
    case "done":
      return { type: "done", info: payload };
    case "error":
      throw new ApiError(payload.status, payload.message);
    default:
      return null;
  }
}

/** The backend's own explanation ({"detail": "..."}), or a general one. */
async function errorMessage(response: Response, invalidRequest?: string): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail; // e.g. our 429 and 413 messages
  } catch {
    // not JSON
  }
  if (response.status === 422 && invalidRequest) return invalidRequest;
  return `The server answered with an error (${response.status}). Try again.`;
}

/** The full text of an article, from GET /articles/{no}. */
export type Article = {
  article_no: string;
  article_title: string | null;
  part: string | null;
  body: string;
  amendment_notes: string[];
  doc_title: string;
};

export async function fetchArticle(articleNo: string, signal?: AbortSignal): Promise<Article> {
  const response = await send(`/articles/${encodeURIComponent(articleNo)}`, { signal });
  if (!response.ok) {
    throw new ApiError(
      response.status,
      response.status === 404 ? `Article ${articleNo} isn't in the database.` : await errorMessage(response),
    );
  }
  return response.json();
}

/** A row from GET /documents. */
export type DocumentInfo = {
  id: string;
  title: string;
  source: string; // e.g. "data/uploads/notes.pdf"
  status: "pending" | "processing" | "ready" | "failed";
  chunk_count: number;
  error: string | null; // why it failed, in words for people
  created_at: string; // ISO date
  uploaded: boolean; // added through this page (the Constitution was not)
};

/** The backend's limit (MAX_UPLOAD_MB); it checks again, this only saves a wasted upload. */
export const MAX_UPLOAD_MB = 10;
export const UPLOAD_TYPES = [".pdf", ".md", ".txt"];

export async function listDocuments(signal?: AbortSignal): Promise<DocumentInfo[]> {
  const response = await send("/documents", { signal });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return response.json();
}

/** Upload a file. The answer comes back at once with status "processing";
 * poll listDocuments() to see it become "ready" or "failed". */
export async function uploadDocument(file: File): Promise<DocumentInfo> {
  const form = new FormData();
  form.append("file", file);
  const response = await send("/documents/upload", { method: "POST", body: form });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
  return response.json();
}

export async function deleteDocument(id: string): Promise<void> {
  const response = await send(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response));
}
