import type {
  PaginatedProducts,
  RecommendationResponse,
  SessionData,
} from '../types';

const BASE_URL = import.meta.env.VITE_API_BASE_URL
  ? `${import.meta.env.VITE_API_BASE_URL.replace(/\/+$/, '')}/api`
  : '/api';

const SESSION_KEY = 'gemini_ecommerce_session_id';

/**
 * Get or initialize persistent anonymous session ID
 */
export function getSessionId(): string {
  let sessionId = localStorage.getItem(SESSION_KEY);
  if (!sessionId) {
    if (typeof crypto !== 'undefined' && crypto.randomUUID) {
      sessionId = crypto.randomUUID();
    } else {
      sessionId = 'sess_' + Math.random().toString(36).substring(2, 15);
    }
    localStorage.setItem(SESSION_KEY, sessionId);
  }
  return sessionId;
}

/**
 * Set or switch to a new session ID
 */
export function setSessionId(newId: string): void {
  localStorage.setItem(SESSION_KEY, newId);
}

/**
 * Internal helper for authenticated fetch requests
 */
async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const sessionId = getSessionId();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-Session-ID': sessionId,
    ...(options.headers as Record<string, string> || {}),
  };

  const response = await fetch(`${BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(`API Error [${response.status}]: ${errorText || response.statusText}`);
  }

  return response.json();
}

export const api = {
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
   * Toggle like or submit rating for a product
   */
  async likeProduct(productId: number, isLiked: boolean, rating?: number | null): Promise<any> {
    return request('/products/like', {
      method: 'POST',
      body: JSON.stringify({
        session_id: getSessionId(),
        product_id: productId,
        is_liked: isLiked,
        rating: rating ?? null,
      }),
    });
  },

  /**
   * Get AI recommendations for active session
   */
  async getRecommendations(limit = 4): Promise<RecommendationResponse> {
    const sessionId = getSessionId();
    return request<RecommendationResponse>(`/recommendations?session_id=${sessionId}&limit=${limit}`);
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
