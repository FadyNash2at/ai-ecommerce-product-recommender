import type {
  PaginatedProducts,
  RecommendationResponse,
  SessionData,
  AlsoLikedResponse,
  SessionHistoryResponse,
  ClientSessionItem,
} from '../types';

const BASE_URL = import.meta.env.VITE_API_BASE_URL
  ? `${import.meta.env.VITE_API_BASE_URL.replace(/\/+$/, '')}/api`
  : '/api';

const SESSION_KEY = 'gemini_ecommerce_session_id';
const CLIENT_KEY = 'novacommerce_client_id';

export const UUID_V4_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export class ApiError extends Error {
  status: number;
  detail: string;
  code?: string;

  constructor(status: number, detail: string, code?: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.code = code;
    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

/**
 * Maps an API error or unknown error to a user-friendly message.
 */
export function friendlyMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 0) {
      return err.detail;
    }
    if (err.status === 403) {
      return 'This session is read-only (demo user).';
    }
    if (err.status === 404) {
      return 'Not found - the session may have been reset.';
    }
    if (err.status === 422) {
      return `Invalid input: ${err.detail}`;
    }
    if (err.status === 429) {
      return 'Too many requests - please wait a moment.';
    }
    if (err.status >= 500) {
      return 'Server error. Please try again.';
    }
    return err.detail || 'An unexpected error occurred.';
  }

  if (err instanceof Error) {
    return err.message;
  }

  return 'An unexpected error occurred.';
}

/**
 * Generate an RFC 4122 v4 compliant UUID using cryptographically secure random values.
 * Falls back to crypto.getRandomValues when crypto.randomUUID is unavailable (e.g. non-secure contexts).
 */
export function generateUuidV4(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }

  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    // Set version nibble to 4 (0100xxxx)
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    // Set variant bits to 10xx (10xxxxxx)
    bytes[8] = (bytes[8] & 0x3f) | 0x80;

    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20, 32)}`;
  }

  throw new Error('Web Crypto API is required for UUID generation');
}

/**
 * Get or initialize persistent client ID for this browser
 */
export function getClientId(): string {
  let clientId = localStorage.getItem(CLIENT_KEY);
  if (!clientId || !UUID_V4_REGEX.test(clientId)) {
    clientId = generateUuidV4();
    localStorage.setItem(CLIENT_KEY, clientId);
  }
  return clientId;
}

/**
 * Get or initialize persistent anonymous session ID
 */
export function getSessionId(): string {
  let sessionId = localStorage.getItem(SESSION_KEY);
  if (!sessionId || !UUID_V4_REGEX.test(sessionId)) {
    sessionId = generateUuidV4();
    localStorage.setItem(SESSION_KEY, sessionId);
  }
  return sessionId;
}

/**
 * Set or switch to a new session ID
 */
export function setSessionId(newId: string): void {
  const trimmed = newId.trim();
  if (!UUID_V4_REGEX.test(trimmed)) {
    throw new Error('Invalid session ID');
  }
  localStorage.setItem(SESSION_KEY, trimmed.toLowerCase());
}

/**
 * Internal helper for authenticated fetch requests with timeout and structured error handling
 */
async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const sessionId = getSessionId();
  const clientId = getClientId();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-Session-ID': sessionId,
    'X-Client-ID': clientId,
    ...((options.headers as Record<string, string>) || {}),
  };

  const controller = new AbortController();
  let timedOut = false;
  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, 15000);

  // If caller provided an AbortSignal, forward its abort
  if (options.signal) {
    options.signal.addEventListener('abort', () => controller.abort());
  }

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${endpoint}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch (err: unknown) {
    if (timedOut || (err instanceof DOMException && err.name === 'AbortError')) {
      throw new ApiError(0, 'The request timed out.');
    }
    throw new ApiError(0, 'Cannot reach the server. Is the backend running?');
  } finally {
    clearTimeout(timeoutId);
  }

  if (!response.ok) {
    let detail = response.statusText || 'Unknown error';
    let code: string | undefined;

    try {
      const data = await response.json();
      if (data && typeof data === 'object') {
        if (data.code && typeof data.code === 'string') {
          code = data.code;
        }

        if (Array.isArray(data.detail)) {
          // FastAPI validation error array: [{ loc, msg, type }]
          detail = data.detail
            .map((item: { loc?: unknown[]; msg?: string }) => {
              const field = Array.isArray(item.loc) && item.loc.length > 0
                ? item.loc[item.loc.length - 1]
                : 'field';
              return `${field}: ${item.msg || 'invalid value'}`;
            })
            .join('; ');
        } else if (typeof data.detail === 'string') {
          detail = data.detail;
        }
      }
    } catch {
      // Non-JSON response, fall back to statusText
      detail = response.statusText || 'Unknown error';
    }

    throw new ApiError(response.status, detail, code);
  }

  return response.json();
}

export const api = {
  /**
   * Create a new session or resume an existing session
   */
  async createOrResumeSession(sessionId?: string, displayName?: string): Promise<SessionData> {
    return request<SessionData>('/user/session', {
      method: 'POST',
      body: JSON.stringify({
        session_id: sessionId || undefined,
        display_name: displayName || undefined,
      }),
    });
  },

  /**
   * Get paginated recommendation history for current session
   */
  async getSessionHistory(page = 1, pageSize = 10): Promise<SessionHistoryResponse> {
    const sessionId = getSessionId();
    return request<SessionHistoryResponse>(
      `/user/session/history?session_id=${sessionId}&page=${page}&page_size=${pageSize}`
    );
  },

  /**
   * List all sessions associated with this browser client ID
   */
  async listMySessions(): Promise<ClientSessionItem[]> {
    return request<ClientSessionItem[]>('/user/sessions');
  },
  /**
   * Fetch paginated products with optional filters
   */
  async getProducts(params: {
    category?: string;
    search?: string;
    sortBy?: string;
    page?: number;
    pageSize?: number;
  }): Promise<PaginatedProducts> {
    const query = new URLSearchParams();
    if (params.category && params.category !== 'All') query.set('category', params.category);
    if (params.search) query.set('search', params.search);
    if (params.sortBy) query.set('sort_by', params.sortBy);
    if (params.page) query.set('page', params.page.toString());
    if (params.pageSize) query.set('page_size', params.pageSize.toString());
    query.set('session_id', getSessionId());

    return request<PaginatedProducts>(`/products?${query.toString()}`);
  },

  /**
   * Fetch product categories
   */
  async getCategories(): Promise<string[]> {
    return request<string[]>('/products/categories');
  },

  /**
   * Toggle like for a product
   */
  async likeProduct(productId: number, isLiked: boolean): Promise<any> {
    return request('/products/like', {
      method: 'POST',
      body: JSON.stringify({
        session_id: getSessionId(),
        product_id: productId,
        is_liked: isLiked,
      }),
    });
  },

  /**
   * Submit or clear (score=null) a rating for a product
   */
  async rateProduct(productId: number, score: number | null): Promise<any> {
    return request('/products/rate', {
      method: 'POST',
      body: JSON.stringify({
        session_id: getSessionId(),
        product_id: productId,
        score: score ?? null,
      }),
    });
  },

  /**
   * Get products frequently co-liked with the given product
   */
  async getAlsoLiked(productId: number, limit = 4): Promise<AlsoLikedResponse> {
    const sessionId = getSessionId();
    return request<AlsoLikedResponse>(`/products/${productId}/also-liked?limit=${limit}&session_id=${sessionId}`);
  },

  /**
   * Get AI recommendations for active session
   */
  async getRecommendations(limit = 4, refresh = false): Promise<RecommendationResponse> {
    const sessionId = getSessionId();
    const refreshParam = refresh ? '&refresh=true' : '';
    return request<RecommendationResponse>(`/recommendations?session_id=${sessionId}&limit=${limit}${refreshParam}`);
  },

  /**
   * Get active user session details and liked history
   */
  async getUserSession(): Promise<SessionData> {
    const sessionId = getSessionId();
    return request<SessionData>(`/user/session?session_id=${sessionId}`);
  },

  /**
   * Reset current session interactions
   */
  async resetUserSession(): Promise<SessionData> {
    const sessionId = getSessionId();
    return request<SessionData>(`/user/session/reset?session_id=${sessionId}`, {
      method: 'POST',
    });
  },
};
