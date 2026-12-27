import React from 'react';
import { Sparkles, RefreshCw, Heart, ArrowRight, Eye, Terminal, AlertCircle, AlertTriangle } from 'lucide-react';
import type { RecommendationItem, Product, AIMetadata } from '../types';

interface RecommendationsSectionProps {
  recommendations: RecommendationItem[];
  isLoading: boolean;
  error?: string | null;
  onRetry?: () => void;
  source: string;
  likedCount: number;
  metadata?: AIMetadata | null;
  isCached?: boolean;
  onRefresh: () => void;
  onLikeProduct: (productId: number) => Promise<void>;
  onScrollToCatalog: () => void;
  onProductClick?: (product: Product) => void;
  onOpenInspector?: () => void;
}

export const RecommendationsSection: React.FC<RecommendationsSectionProps> = ({
  recommendations,
  isLoading,
  error,
  onRetry,
  source,
  likedCount,
  metadata,
  isCached,
  onRefresh,
  onLikeProduct,
  onScrollToCatalog,
  onProductClick,
  onOpenInspector,
}) => {
  const isAiPowered = source === 'gemini';
  const handleRetry = onRetry || onRefresh;

  return (
    <section id="recommendations-section" className="my-8 scroll-mt-20">
      <div className="bg-gradient-to-br from-indigo-900 via-slate-900 to-purple-950 rounded-3xl p-6 sm:p-8 text-white shadow-xl relative overflow-hidden">
        {/* Ambient Glow Effects */}
        <div className="absolute -top-24 -right-24 w-96 h-96 bg-purple-500/20 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute -bottom-24 -left-24 w-96 h-96 bg-brand-500/20 rounded-full blur-3xl pointer-events-none" />

        {/* Section Header */}
        <div className="relative z-10 flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-purple-500/20 border border-purple-400/30 text-purple-300">
              <Sparkles className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xl sm:text-2xl font-bold tracking-tight">
                  Recommended For You
                </h2>
                {metadata?.status === 'fallback_rate_limited' ? (
                  <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30">
                    AI quota cooldown, showing fallback picks
                  </span>
                ) : (
                  <span
                    className={`text-[11px] font-semibold px-2 py-0.5 rounded-full uppercase tracking-wider ${
                      isAiPowered
                        ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                        : 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30'
                    }`}
                  >
                    {isAiPowered ? 'Gemini AI Live' : 'Trending Engine'}
                  </span>
                )}
                {isCached && (
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                    cached
                  </span>
                )}
              </div>
              <p className="text-xs sm:text-sm text-slate-300 mt-0.5">
                {likedCount > 0
                  ? `Personalized based on ${likedCount} item${likedCount > 1 ? 's' : ''} you engaged with`
                  : 'Start liking products below to train your personal AI shopper'}
              </p>
            </div>
          </div>

          {/* Action Controls: Inspect AI + Refresh */}
          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
            {metadata && (
              <button
                onClick={onOpenInspector}
                className="flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-semibold bg-purple-500/20 hover:bg-purple-500/30 border border-purple-400/40 text-purple-200 backdrop-blur-md transition-all active:scale-95 shadow-sm group"
                title="Inspect the exact prompt, raw output, and AI reasoning"
              >
                <Terminal className="w-3.5 h-3.5 text-purple-300 group-hover:rotate-12 transition-transform" />
                <span>Inspect AI Output</span>
                <span className="text-[10px] bg-purple-950/80 px-1.5 py-0.5 rounded-md font-mono text-purple-300 border border-purple-700/50">
                  {metadata.latency_ms}ms
                </span>
              </button>
            )}

            <button
              type="button"
              onClick={() => onRefresh()}
              disabled={isLoading}
              className="flex items-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-semibold bg-white/10 hover:bg-white/20 border border-white/20 text-white backdrop-blur-md transition-all active:scale-95 disabled:opacity-50 shadow-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
              <span>{isLoading ? 'Thinking...' : 'Refresh Suggestions'}</span>
            </button>
          </div>
        </div>

        {/* Content Area */}
        <div className="relative z-10">
          {/* Warning line when error occurs but previous recommendations remain visible */}
          {error && recommendations.length > 0 && (
            <div className="mb-4 px-4 py-2.5 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-200 flex items-center justify-between text-xs backdrop-blur-md">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-300 shrink-0" />
                <span>Failed to update suggestions: {error}</span>
              </div>
              <button
                type="button"
                onClick={handleRetry}
                className="underline hover:text-white font-semibold transition-colors ml-2 shrink-0"
              >
                Try again
              </button>
            </div>
          )}

          {/* Loading Skeletons */}
          {isLoading ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {[1, 2, 3, 4].map((i) => (
                <div
                  key={i}
                  className="bg-white/5 border border-white/10 rounded-2xl p-4 animate-pulse flex flex-col"
                >
                  <div className="w-full h-36 bg-white/10 rounded-xl mb-3" />
                  <div className="h-4 bg-white/15 rounded w-3/4 mb-2" />
                  <div className="h-3 bg-white/10 rounded w-1/2 mb-4" />
                  <div className="h-8 bg-purple-500/10 rounded-xl mt-auto" />
                </div>
              ))}
            </div>
          ) : error && recommendations.length === 0 ? (
            /* Error Card when no previous recommendations exist */
            <div className="text-center py-10 px-4 bg-white/5 rounded-2xl border border-red-400/30">
              <AlertCircle className="w-10 h-10 text-red-400 mx-auto mb-3" />
              <h3 className="text-lg font-semibold text-white mb-1">
                Failed to Load Recommendations
              </h3>
              <p className="text-sm text-slate-300 max-w-md mx-auto mb-4">
                {error}
              </p>
              <button
                type="button"
                onClick={handleRetry}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-white/10 hover:bg-white/20 border border-white/20 text-white font-medium text-xs shadow-lg transition-all"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Try again</span>
              </button>
            </div>
          ) : recommendations.length > 0 ? (
            /* Recommendations Grid */
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {recommendations.map((item) => (
                <div
                  key={item.id}
                  onClick={() =>
                    onProductClick?.({
                      id: item.id,
                      title: item.title,
                      description: item.description || '',
                      category: item.category,
                      brand: item.brand || null,
                      price: item.price,
                      image_url: item.image_url,
                      rating: item.rating || 4.5,
                      rating_count: 140,
                      tags: item.tags || [],
                      specs: item.specs || {},
                      is_liked: false,
                    })
                  }
                  className="group bg-white/10 hover:bg-white/15 border border-white/10 hover:border-purple-400/40 rounded-2xl p-3.5 flex flex-col justify-between transition-all duration-300 backdrop-blur-sm cursor-pointer"
                  title="Click to view full specifications"
                >
                  <div>
                    {/* Thumbnail Image */}
                    <div className="relative w-full h-36 rounded-xl overflow-hidden mb-3 bg-slate-800">
                      <img
                        src={item.image_url || `/products/product-${item.id}.svg`}
                        alt={item.title}
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                        onError={(e) => {
                          const target = e.target as HTMLImageElement;
                          const fallback = `/products/product-${item.id}.svg`;
                          if (!target.src.endsWith(fallback)) {
                            target.src = fallback;
                          }
                        }}
                      />
                      <span className="absolute top-2 left-2 bg-black/60 backdrop-blur-md text-[10px] text-white px-2 py-0.5 rounded-full font-medium">
                        {item.category}
                      </span>
                      <div className="absolute inset-0 bg-slate-900/30 opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex items-center justify-center">
                        <span className="px-2.5 py-1 rounded-full bg-white/90 text-slate-900 text-[10px] font-bold flex items-center gap-1 shadow-md">
                          <Eye className="w-3 h-3 text-purple-600" />
                          View Specs
                        </span>
                      </div>
                    </div>

                    {/* Title & Price */}
                    <div className="flex items-start justify-between gap-1.5 mb-2">
                      <h4
                        className="text-sm font-semibold text-white line-clamp-2 leading-snug group-hover:text-purple-300 transition-colors"
                        title={item.title}
                      >
                        {item.title}
                      </h4>
                      <span className="text-sm font-bold text-emerald-400 shrink-0">
                        ${item.price.toFixed(2)}
                      </span>
                    </div>

                    {/* Badges: Collaborative Co-Shoppers and Heuristic Tag */}
                    <div className="flex flex-wrap items-center gap-1.5 mb-2">
                      {item.also_liked_by && item.also_liked_by > 0 ? (
                        <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-200 border border-purple-400/30">
                          👥 {item.also_liked_by} shopper{item.also_liked_by > 1 ? 's' : ''}
                        </span>
                      ) : null}
                      {item.ranked_by === 'heuristic' && (
                        <span className="inline-flex items-center text-[10px] font-medium px-2 py-0.5 rounded-full bg-amber-950/80 text-amber-300 border border-amber-800/50">
                          heuristic
                        </span>
                      )}
                    </div>

                    {/* AI Explanation Badge */}
                    <div className="bg-purple-950/60 border border-purple-500/30 rounded-xl p-2.5 mb-3">
                      <div className="flex items-start gap-1.5">
                        <Sparkles className="w-3.5 h-3.5 text-purple-400 shrink-0 mt-0.5" />
                        <p className="text-[11px] text-purple-200 leading-tight font-medium">
                          {item.reason}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Action Bar */}
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      onLikeProduct(item.id);
                    }}
                    className="w-full py-2 px-3 rounded-xl bg-white/10 hover:bg-white/20 border border-white/10 flex items-center justify-center gap-1.5 text-xs font-semibold text-white transition-all active:scale-95"
                  >
                    <Heart className="w-3.5 h-3.5 text-rose-400" />
                    <span>Like this recommendation</span>
                  </button>
                </div>
              ))}
            </div>
          ) : (
            /* Cold Start Empty State */
            <div className="text-center py-10 px-4 bg-white/5 rounded-2xl border border-white/10">
              <Sparkles className="w-10 h-10 text-purple-400 mx-auto mb-3 animate-bounce" />
              <h3 className="text-lg font-semibold text-white mb-1">
                Your Personal Shopper is Ready
              </h3>
              <p className="text-sm text-slate-300 max-w-md mx-auto mb-4">
                Like any products in the catalog below, and Gemini will instantly build custom
                recommendations based on your exact preferences.
              </p>
              <button
                onClick={onScrollToCatalog}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-gradient-to-r from-brand-500 to-purple-600 hover:from-brand-600 hover:to-purple-700 text-white font-medium text-xs shadow-lg transition-all"
              >
                <span>Browse Catalog</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
};
