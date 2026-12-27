export interface Product {
  id: number;
  title: string;
  description: string;
  price: number;
  category: string;
  brand?: string | null;
  image_url: string;
  rating: number;
  rating_count: number;
  tags: string[];
  specs?: Record<string, string>;
  is_liked?: boolean;
  user_rating?: number | null;
}

export interface RecommendationItem {
  id: number;
  title: string;
  description?: string;
  category: string;
  brand?: string | null;
  price: number;
  image_url: string;
  rating?: number;
  tags: string[];
  specs?: Record<string, string>;
  reason: string;
  confidence?: number | null;
  also_liked_by?: number;
  because_you_liked?: number[];
  candidate_source?: string;
  ranked_by?: 'gemini' | 'heuristic';
}

export interface AlsoLikedProduct extends Product {
  also_liked_by: number;
}

export interface AlsoLikedResponse {
  product_id: number;
  source: 'collaborative' | 'category_fallback';
  items: AlsoLikedProduct[];
}

export interface AIMetadata {
  model: string;
  source: string;
  status: string;
  latency_ms: number;
  generated_at: string;
  user_profile: Array<{
    id: number;
    title: string;
    category: string;
    brand?: string | null;
    user_rating?: number | null;
    tags: string[];
  }>;
  candidate_count: number;
  prompt_used?: string | null;
  raw_response?: string | null;
  summary: string;
}

export interface RecommendationResponse {
  session_id?: string | null;
  recommendations: RecommendationItem[];
  based_on_product_ids: number[];
  source: string;
  status: string;
  ai_metadata?: AIMetadata;
  cached?: boolean;
}

export interface RecommendationLogItem {
  id: number;
  title: string;
  reason: string;
  also_liked_by: number;
  candidate_source?: string;
}

export interface RecommendationLogProduct {
  id: number;
  title: string;
}

export interface RecommendationLogOut {
  id: number;
  created_at?: string;
  source: string;
  model: string;
  latency_ms: number;
  input_products: RecommendationLogProduct[];
  items: RecommendationLogItem[];
}

export interface SessionHistoryResponse {
  items: RecommendationLogOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface ClientSessionItem {
  id: string;
  display_name?: string | null;
  created_at?: string;
  last_seen_at?: string;
  liked_count: number;
  rated_count: number;
  recommendation_count: number;
}

export interface SessionData {
  id: string;
  is_synthetic?: boolean;
  client_id?: string | null;
  display_name?: string | null;
  created_at?: string;
  last_seen_at?: string;
  liked_products: Product[];
  rated_products: Product[];
  total_interactions: number;
  recent_recommendations?: RecommendationLogOut[];
}

export interface PaginatedProducts {
  items: Product[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  categories: string[];
}
