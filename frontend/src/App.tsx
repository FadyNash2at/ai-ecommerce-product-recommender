import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Navbar } from './components/Navbar';
import { RecommendationsSection } from './components/RecommendationsSection';
import { ProductGrid } from './components/ProductGrid';
import { SessionDrawer } from './components/SessionDrawer';
import { ProductDetailsModal } from './components/ProductDetailsModal';
import { AIInspectorModal } from './components/AIInspectorModal';
import { api, getSessionId, setSessionId, friendlyMessage } from './services/api';
import { useToast } from './components/Toast';
import type { Product, RecommendationItem, SessionData, AIMetadata } from './types';
import { Sparkles, ShoppingBag, ShieldCheck, Database, Cpu, Bot, ArrowRight, X } from 'lucide-react';

export const App: React.FC = () => {
  const { toast } = useToast();

  // Session State
  const [sessionId, setSessionIdState] = useState<string>(getSessionId());
  const [sessionData, setSessionData] = useState<SessionData | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);

  // Selected Product for Details & Specs Modal
  const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);

  // AI Inspector State
  const [isAiInspectorOpen, setIsAiInspectorOpen] = useState<boolean>(false);
  const [aiReactionToast, setAiReactionToast] = useState<{
    message: string;
    latency_ms: number;
    count: number;
  } | null>(null);

  // Catalog State
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string>('All');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [debouncedSearch, setDebouncedSearch] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('popular');
  const [page, setPage] = useState<number>(1);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [isCatalogLoading, setIsCatalogLoading] = useState<boolean>(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  // Recommendations State
  const [recommendations, setRecommendations] = useState<RecommendationItem[]>([]);
  const [recomMetadata, setRecomMetadata] = useState<AIMetadata | null>(null);
  const [recomSource, setRecomSource] = useState<string>('fallback_popularity');
  const [isRecomLoading, setIsRecomLoading] = useState<boolean>(true);
  const [isRecomCached, setIsRecomCached] = useState<boolean>(false);
  const [recomError, setRecomError] = useState<string | null>(null);

  // Debounce and single-flight tracking refs
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reqIdRef = useRef<number>(0);
  const hasBootstrappedRef = useRef<boolean>(false);

  // Debounce search input
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchQuery);
      setPage(1); // Reset to page 1 on new search
    }, 300);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  // Load user session
  const loadSession = useCallback(async () => {
    try {
      const data = await api.getUserSession();
      setSessionData(data);
    } catch (err) {
      console.warn('Session not found or error loading session, resuming/creating:', err);
      try {
        const currentId = getSessionId();
        const sess = await api.createOrResumeSession(currentId);
        setSessionId(sess.id);
        setSessionIdState(sess.id);
        setSessionData(sess);
      } catch (resumeErr) {
        console.error('Failed to resume session:', resumeErr);
      }
    }
  }, []);

  // Load recommendations with request sequencing to ignore stale responses
  const loadRecommendations = useCallback(
    async ({ userTriggered = false, refresh = false }: { userTriggered?: boolean; refresh?: boolean } = {}) => {
      const thisReqId = ++reqIdRef.current;
      setIsRecomLoading(true);
      setIsRecomCached(false);
      setRecomError(null);
      try {
        const res = await api.getRecommendations(4, refresh);
        if (thisReqId !== reqIdRef.current) {
          return; // Ignore stale response
        }
        setRecommendations(res.recommendations);
        setRecomSource(res.source);
        setIsRecomCached(res.cached ?? false);
        if (res.ai_metadata) {
          setRecomMetadata(res.ai_metadata);
          if (userTriggered && !res.cached) {
            setAiReactionToast({
              message: `AI generated ${res.recommendations.length} tailored recommendations`,
              latency_ms: res.ai_metadata.latency_ms,
              count: res.recommendations.length,
            });
          }
        }
      } catch (err) {
        if (thisReqId === reqIdRef.current) {
          console.error('Failed to load recommendations:', err);
          setRecomError(friendlyMessage(err));
        }
      } finally {
        if (thisReqId === reqIdRef.current) {
          setIsRecomLoading(false);
        }
      }
    },
    []
  );

  // Dedicated refresh handler that cancels any pending debounce timer before requesting fresh recommendations
  const handleRefreshRecommendations = useCallback(() => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    void loadRecommendations({ userTriggered: true, refresh: true });
  }, [loadRecommendations]);

  // Schedule debounced recommendations update (1500ms)
  const scheduleDebouncedRecommendations = useCallback(() => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    debounceTimerRef.current = setTimeout(() => {
      loadRecommendations({ userTriggered: true, refresh: false });
    }, 1500);
  }, [loadRecommendations]);

  // Clear debounce timer on unmount
  useEffect(() => {
    return () => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
    };
  }, []);

  // Auto-hide AI reaction toast
  useEffect(() => {
    if (aiReactionToast) {
      const timer = setTimeout(() => {
        setAiReactionToast(null);
      }, 7000);
      return () => clearTimeout(timer);
    }
  }, [aiReactionToast]);

  // Load products catalog
  const loadProducts = useCallback(async () => {
    setIsCatalogLoading(true);
    setCatalogError(null);
    try {
      const res = await api.getProducts({
        category: selectedCategory,
        search: debouncedSearch,
        sortBy,
        page,
        pageSize: 12,
      });
      setProducts(res.items);
      setCategories(res.categories);
      setTotalPages(res.total_pages);
    } catch (err) {
      console.error('Failed to load products:', err);
      setCatalogError(friendlyMessage(err));
    } finally {
      setIsCatalogLoading(false);
    }
  }, [selectedCategory, debouncedSearch, sortBy, page]);

  // Initial bootstrap: ensure session exists before loading products and recommendations
  useEffect(() => {
    const bootstrap = async () => {
      try {
        const currentId = getSessionId();
        const sess = await api.createOrResumeSession(currentId);
        setSessionId(sess.id);
        setSessionIdState(sess.id);
        setSessionData(sess);
      } catch (err) {
        console.warn('Initial session resume failed, generating fresh session:', err);
        try {
          const freshSess = await api.createOrResumeSession();
          setSessionId(freshSess.id);
          setSessionIdState(freshSess.id);
          setSessionData(freshSess);
        } catch (fallbackErr) {
          console.error('Fatal session bootstrap error:', fallbackErr);
        }
      }
      await Promise.all([loadProducts(), loadRecommendations({ userTriggered: false, refresh: false })]);
    };

    if (!hasBootstrappedRef.current) {
      hasBootstrappedRef.current = true;
      bootstrap();
    } else {
      loadProducts();
    }
  }, [loadProducts, loadRecommendations]);

  // Handlers
  const handleLikeToggle = async (productId: number, newLikedState: boolean) => {
    // Optimistic UI update on catalog & active modal
    setProducts((prev) =>
      prev.map((p) => (p.id === productId ? { ...p, is_liked: newLikedState } : p))
    );
    setSelectedProduct((prev) =>
      prev && prev.id === productId ? { ...prev, is_liked: newLikedState } : prev
    );

    try {
      await api.likeProduct(productId, newLikedState);
      // Refresh session history immediately
      await loadSession();
      // Debounce recommendations update
      scheduleDebouncedRecommendations();
    } catch (err) {
      console.error('Error toggling like:', err);
      // Revert ONLY the affected product (no full reload)
      setProducts((prev) =>
        prev.map((p) => (p.id === productId ? { ...p, is_liked: !newLikedState } : p))
      );
      setSelectedProduct((prev) =>
        prev && prev.id === productId ? { ...prev, is_liked: !newLikedState } : prev
      );
      toast.error(friendlyMessage(err));
    }
  };

  const handleRate = async (productId: number, rating: number | null) => {
    const previousRating = products.find((p) => p.id === productId)?.user_rating ?? null;

    // Optimistic UI update of user_rating ONLY (do not set is_liked)
    setProducts((prev) =>
      prev.map((p) => (p.id === productId ? { ...p, user_rating: rating } : p))
    );
    setSelectedProduct((prev) =>
      prev && prev.id === productId ? { ...prev, user_rating: rating } : prev
    );

    try {
      await api.rateProduct(productId, rating);
      // Refresh session history immediately
      await loadSession();
      // Debounce recommendations update
      scheduleDebouncedRecommendations();
    } catch (err) {
      console.error('Error rating product:', err);
      // Revert ONLY the affected product (no full reload)
      setProducts((prev) =>
        prev.map((p) => (p.id === productId ? { ...p, user_rating: previousRating } : p))
      );
      setSelectedProduct((prev) =>
        prev && prev.id === productId ? { ...prev, user_rating: previousRating } : prev
      );
      toast.error(friendlyMessage(err));
    }
  };

  const handleUnlikeInDrawer = async (productId: number) => {
    const removedProduct = sessionData?.liked_products.find((p) => p.id === productId);

    // Optimistic updates
    if (removedProduct) {
      setSessionData((prev) =>
        prev ? { ...prev, liked_products: prev.liked_products.filter((p) => p.id !== productId) } : prev
      );
    }
    setProducts((prev) =>
      prev.map((p) => (p.id === productId ? { ...p, is_liked: false } : p))
    );
    setSelectedProduct((prev) =>
      prev && prev.id === productId ? { ...prev, is_liked: false } : prev
    );

    try {
      await api.likeProduct(productId, false);
      await loadSession();
      scheduleDebouncedRecommendations();
    } catch (err) {
      console.error('Error unliking in drawer:', err);
      // Revert ONLY the affected product
      if (removedProduct) {
        setSessionData((prev) =>
          prev ? { ...prev, liked_products: [...prev.liked_products, removedProduct] } : prev
        );
      }
      setProducts((prev) =>
        prev.map((p) => (p.id === productId ? { ...p, is_liked: true } : p))
      );
      setSelectedProduct((prev) =>
        prev && prev.id === productId ? { ...prev, is_liked: true } : prev
      );
      toast.error(friendlyMessage(err));
    }
  };

  const handleResetSession = async () => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    try {
      const resetData = await api.resetUserSession();
      setSessionData(resetData);
      toast.success('Session reset successfully');
      await loadProducts();
      await loadRecommendations({ userTriggered: false, refresh: false });
    } catch (err) {
      console.error('Failed to reset session:', err);
      toast.error(`Failed to reset session: ${friendlyMessage(err)}`);
      throw err;
    }
  };

  const handleSwitchSession = async (newId: string) => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    try {
      const switched = await api.createOrResumeSession(newId);
      setSessionId(switched.id);
      setSessionIdState(switched.id);
      setSessionData(switched);
      await Promise.all([loadProducts(), loadRecommendations({ userTriggered: false, refresh: false })]);
    } catch (err) {
      console.error('Failed to switch session:', err);
      toast.error(`Failed to switch session: ${friendlyMessage(err)}`);
      throw err;
    }
  };

  const handleCreateNewSession = async () => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    try {
      const newSess = await api.createOrResumeSession();
      setSessionId(newSess.id);
      setSessionIdState(newSess.id);
      setSessionData(newSess);
      toast.success('New session created');
      await Promise.all([loadProducts(), loadRecommendations({ userTriggered: false, refresh: false })]);
    } catch (err) {
      console.error('Failed to create new session:', err);
      toast.error(`Failed to create session: ${friendlyMessage(err)}`);
      throw err;
    }
  };

  const handleUpdateDisplayName = async (name: string) => {
    try {
      const updated = await api.createOrResumeSession(sessionId, name);
      setSessionData(updated);
      toast.success('Session name updated');
    } catch (err) {
      console.error('Failed to update display name:', err);
      toast.error(`Failed to rename session: ${friendlyMessage(err)}`);
      throw err;
    }
  };

  const scrollToRecommendations = () => {
    const el = document.getElementById('recommendations-section');
    el?.scrollIntoView({ behavior: 'smooth' });
  };

  const scrollToCatalog = () => {
    const el = document.getElementById('catalog-section');
    el?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 selection:bg-purple-100 selection:text-purple-800">
      {/* Navigation Bar */}
      <Navbar
        likedCount={sessionData?.liked_products.length ?? 0}
        sessionId={sessionId}
        displayName={sessionData?.display_name}
        onOpenSessionDrawer={() => setIsDrawerOpen(true)}
        onScrollToRecommendations={scrollToRecommendations}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
      />

      {/* Main Container */}
      <main className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 w-full">
        {/* Hero Header */}
        <div className="mb-6 bg-gradient-to-r from-slate-900 via-indigo-950 to-purple-950 rounded-3xl p-6 sm:p-10 text-white shadow-lg relative overflow-hidden">
          <div className="relative z-10 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 backdrop-blur-md border border-white/15 text-xs font-medium text-purple-200 mb-3">
              <Sparkles className="w-3.5 h-3.5 text-purple-400" />
              <span>Context-Aware E-Commerce MVP</span>
            </div>
            <h1 className="text-2xl sm:text-4xl font-extrabold tracking-tight mb-2.5">
              Personalized Shopping <br className="hidden sm:block" />
              <span className="bg-gradient-to-r from-brand-300 via-purple-300 to-indigo-200 bg-clip-text text-transparent">
                Powered by Gemini Studio AI
              </span>
            </h1>
            <p className="text-xs sm:text-sm text-slate-300 leading-relaxed mb-5">
              Interact with the catalog below. As you like or rate items, our async Gemini engine
              dynamically analyzes your taste profile and explains why each recommendation matches you.
            </p>
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-300">
              <div className="flex items-center gap-1.5">
                <Cpu className="w-4 h-4 text-brand-400" />
                <span>FastAPI + Gemini 1.5</span>
              </div>
              <div className="flex items-center gap-1.5">
                <Database className="w-4 h-4 text-emerald-400" />
                <span>PostgreSQL Persistence</span>
              </div>
              <div className="flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-purple-400" />
                <span>Zero Hallucination Grounding</span>
              </div>
            </div>
          </div>
        </div>

        {/* AI Recommendations Bar */}
        <RecommendationsSection
          recommendations={recommendations}
          isLoading={isRecomLoading}
          error={recomError}
          onRetry={handleRefreshRecommendations}
          source={recomSource}
          likedCount={sessionData?.liked_products.length ?? 0}
          metadata={recomMetadata}
          isCached={isRecomCached}
          onRefresh={handleRefreshRecommendations}
          onLikeProduct={(id) => handleLikeToggle(id, true)}
          onScrollToCatalog={scrollToCatalog}
          onProductClick={(p) => setSelectedProduct(p)}
          onOpenInspector={() => setIsAiInspectorOpen(true)}
        />

        {/* Product Catalog Grid */}
        <ProductGrid
          products={products}
          categories={categories}
          selectedCategory={selectedCategory}
          onSelectCategory={(cat) => {
            setSelectedCategory(cat);
            setPage(1);
          }}
          sortBy={sortBy}
          onSortChange={(sort) => {
            setSortBy(sort);
            setPage(1);
          }}
          page={page}
          totalPages={totalPages}
          onPageChange={setPage}
          isLoading={isCatalogLoading}
          error={catalogError}
          onRetry={loadProducts}
          onLikeToggle={handleLikeToggle}
          onRate={handleRate}
          onProductClick={(p) => setSelectedProduct(p)}
        />
      </main>

      {/* Slide-over Session Drawer */}
      <SessionDrawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        sessionData={sessionData}
        onResetSession={handleResetSession}
        onSwitchSession={handleSwitchSession}
        onUnlikeProduct={handleUnlikeInDrawer}
        onCreateNewSession={handleCreateNewSession}
        onUpdateDisplayName={handleUpdateDisplayName}
        onProductClick={(p) => setSelectedProduct(p)}
      />

      {/* Rich Product Details & Specifications Modal */}
      <ProductDetailsModal
        product={selectedProduct}
        onClose={() => setSelectedProduct(null)}
        onLikeToggle={handleLikeToggle}
        onRate={handleRate}
        onSelectProduct={(p) => setSelectedProduct(p)}
      />

      {/* AI Recommender Output & Thought Inspector Modal */}
      <AIInspectorModal
        isOpen={isAiInspectorOpen}
        onClose={() => setIsAiInspectorOpen(false)}
        metadata={recomMetadata}
        recommendations={recommendations}
      />

      {/* Floating Live AI Reaction Notification Toast */}
      {aiReactionToast && (
        <div className="fixed bottom-6 right-6 z-40 max-w-md bg-slate-900/95 border border-purple-500/40 text-white rounded-2xl p-4 shadow-2xl backdrop-blur-xl flex items-center justify-between gap-3 animate-fade-in">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-gradient-to-br from-purple-500/20 to-brand-500/20 text-purple-300 border border-purple-500/30">
              <Bot className="w-5 h-5 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-white">AI Reacted</span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 bg-purple-950 text-purple-300 rounded border border-purple-800">
                  {aiReactionToast.latency_ms}ms
                </span>
              </div>
              <p className="text-xs text-slate-300 mt-0.5 line-clamp-1">
                {aiReactionToast.message}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                setIsAiInspectorOpen(true);
                setAiReactionToast(null);
              }}
              className="px-3 py-1.5 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold transition-colors flex items-center gap-1 shadow-md whitespace-nowrap"
            >
              <span>Inspect</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => setAiReactionToast(null)}
              className="p-1 text-slate-400 hover:text-white rounded-lg transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Modern Footer */}
      <footer className="mt-16 border-t border-slate-200 bg-white py-8 text-slate-500 text-xs">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-lg bg-slate-900 text-white">
              <ShoppingBag className="w-4 h-4" />
            </div>
            <span className="font-bold text-slate-800">NovaCommerce</span>
            <span>• Full Stack E-commerce Product Recommender v1.0</span>
          </div>

          <div className="flex items-center gap-3 text-[11px] text-slate-400">
            <span>React + TypeScript</span>
            <span>•</span>
            <span>FastAPI</span>
            <span>•</span>
            <span>Google Gemini Studio</span>
            <span>•</span>
            <span>Docker Compose</span>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default App;
