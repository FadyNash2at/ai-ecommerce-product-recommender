import React, { useEffect, useState, useCallback } from 'react';
import {
  X,
  Heart,
  Star,
  Tag,
  Sliders,
  Users,
  AlertCircle,
  RefreshCw,
} from 'lucide-react';
import type { Product, AlsoLikedResponse } from '../types';
import { api, friendlyMessage } from '../services/api';

interface ProductDetailsModalProps {
  product: Product | null;
  onClose: () => void;
  onLikeToggle: (productId: number, newLikedState: boolean) => Promise<void>;
  onRate: (productId: number, rating: number | null) => Promise<void>;
  onSelectProduct?: (product: Product) => void;
}

export const ProductDetailsModal: React.FC<ProductDetailsModalProps> = ({
  product,
  onClose,
  onLikeToggle,
  onRate,
  onSelectProduct,
}) => {
  const [hoverRating, setHoverRating] = useState<number | null>(null);
  const [isLiking, setIsLiking] = useState(false);
  const [alsoLiked, setAlsoLiked] = useState<AlsoLikedResponse | null>(null);
  const [isAlsoLikedLoading, setIsAlsoLikedLoading] = useState(false);
  const [alsoLikedError, setAlsoLikedError] = useState<string | null>(null);

  const fetchAlsoLiked = useCallback((productId: number) => {
    setIsAlsoLikedLoading(true);
    setAlsoLikedError(null);
    api
      .getAlsoLiked(productId, 4)
      .then((res) => {
        setAlsoLiked(res);
      })
      .catch((err) => {
        console.error('Failed to load also-liked products:', err);
        setAlsoLikedError(friendlyMessage(err));
      })
      .finally(() => {
        setIsAlsoLikedLoading(false);
      });
  }, []);

  // Close on Escape key
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    if (product) {
      window.addEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'hidden';
    }
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'unset';
    };
  }, [product, onClose]);

  // Fetch also-liked products whenever the viewed product changes
  useEffect(() => {
    if (!product) {
      setAlsoLiked(null);
      setAlsoLikedError(null);
      return;
    }

    fetchAlsoLiked(product.id);
  }, [product, fetchAlsoLiked]);

  if (!product) return null;

  const handleLike = async () => {
    if (isLiking) return;
    try {
      setIsLiking(true);
      await onLikeToggle(product.id, !product.is_liked);
    } finally {
      setIsLiking(false);
    }
  };

  const handleStarClick = async (star: number) => {
    const newRating = product.user_rating === star ? null : star;
    await onRate(product.id, newRating);
  };

  const specsList = product.specs ? Object.entries(product.specs) : [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 md:p-6 bg-slate-900/60 backdrop-blur-sm animate-fade-in overflow-y-auto"
      onClick={onClose}
    >
      {/* Modal Dialog Card */}
      <div
        className="relative w-full max-w-4xl bg-white rounded-3xl shadow-2xl border border-slate-200 overflow-hidden my-auto animate-scale-up"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Close Button */}
        <button
          onClick={onClose}
          className="absolute top-4 right-4 z-20 p-2.5 rounded-full bg-white/90 text-slate-500 hover:text-slate-900 hover:bg-slate-100 border border-slate-200 shadow-sm transition-all"
          title="Close (Esc)"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="grid grid-cols-1 md:grid-cols-2 max-h-[90vh] md:max-h-[85vh] overflow-y-auto">
          {/* Left Column: Product Artwork */}
          <div className="p-6 sm:p-8 bg-slate-50/80 border-b md:border-b-0 md:border-r border-slate-200 flex flex-col justify-center">
            <div>
              {/* Category & Brand Pills */}
              <div className="flex items-center gap-2 mb-4">
                <span className="bg-slate-900 text-white text-xs font-semibold px-3 py-1 rounded-full shadow-sm">
                  {product.category}
                </span>
                {product.brand && (
                  <span className="bg-brand-50 text-brand-700 text-xs font-semibold px-3 py-1 rounded-full border border-brand-200">
                    {product.brand}
                  </span>
                )}
              </div>

              {/* Artwork Container */}
              <div className="relative w-full aspect-square rounded-2xl overflow-hidden bg-white border border-slate-200/80 shadow-inner group">
                <img
                  src={product.image_url || `/products/product-${product.id}.svg`}
                  alt={product.title}
                  className="w-full h-full object-contain p-4 group-hover:scale-105 transition-transform duration-500"
                  onError={(e) => {
                    const target = e.target as HTMLImageElement;
                    const fallback = `/products/product-${product.id}.svg`;
                    if (!target.src.endsWith(fallback)) {
                      target.src = fallback;
                    }
                  }}
                />

                {/* Floating Like Button */}
                <button
                  onClick={handleLike}
                  disabled={isLiking}
                  className={`absolute top-4 right-4 p-3 rounded-full backdrop-blur-md transition-all shadow-md ${
                    product.is_liked
                      ? 'bg-rose-500 text-white scale-110 shadow-rose-500/30'
                      : 'bg-white/90 text-slate-600 hover:text-rose-500 hover:bg-white hover:scale-110'
                  }`}
                  title={product.is_liked ? 'Remove from favorites' : 'Like this item for AI recommendations'}
                >
                  <Heart
                    className={`w-5 h-5 ${
                      product.is_liked ? 'fill-white stroke-white' : ''
                    }`}
                  />
                </button>
              </div>
            </div>
          </div>

          {/* Right Column: Full Info, Specs Table & Rating Controls */}
          <div className="p-6 sm:p-8 flex flex-col justify-between space-y-6">
            <div className="space-y-4">
              {/* Brand Header */}
              {product.brand && (
                <div className="text-xs uppercase tracking-wider font-bold text-brand-600">
                  {product.brand}
                </div>
              )}

              {/* FULL Product Name (No truncation) */}
              <h1 className="text-xl sm:text-2xl font-extrabold text-slate-900 tracking-tight leading-snug">
                {product.title}
              </h1>

              {/* Star Rating & Review Count */}
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-1">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <Star
                      key={star}
                      className={`w-4 h-4 ${
                        star <= Math.round(product.rating)
                          ? 'text-amber-400 fill-amber-400'
                          : 'text-slate-200'
                      }`}
                    />
                  ))}
                </div>
                <span className="text-sm font-bold text-slate-800">
                  {product.rating.toFixed(1)}
                </span>
                <span className="text-xs text-slate-400">
                  ({product.rating_count} verified ratings)
                </span>
              </div>

              {/* Price Display */}
              <div className="flex items-baseline gap-2 pt-1">
                <span className="text-3xl font-extrabold text-slate-900 tracking-tight">
                  ${product.price.toFixed(2)}
                </span>
                <span className="text-xs text-slate-400 font-medium">USD</span>
              </div>

              {/* Full Description */}
              <div className="pt-2">
                <h3 className="text-xs uppercase tracking-wider font-bold text-slate-400 mb-1.5">
                  About this item
                </h3>
                <p className="text-sm text-slate-600 leading-relaxed">
                  {product.description}
                </p>
              </div>

              {/* Technical Specifications Section */}
              <div className="pt-3">
                <div className="flex items-center gap-2 mb-2.5">
                  <Sliders className="w-4 h-4 text-brand-600" />
                  <h3 className="text-xs uppercase tracking-wider font-bold text-slate-800">
                    Technical Specifications
                  </h3>
                </div>

                {specsList.length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 bg-slate-50 p-3 rounded-2xl border border-slate-200/80">
                    {specsList.map(([key, val]) => (
                      <div
                        key={key}
                        className="p-2 bg-white rounded-xl border border-slate-100 flex flex-col shadow-2xs"
                      >
                        <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                          {key}
                        </span>
                        <span className="text-xs font-medium text-slate-800 mt-0.5 break-words">
                          {val}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-3 rounded-xl bg-slate-50 text-xs text-slate-400 border border-slate-100">
                    Standard catalog specifications apply to this item.
                  </div>
                )}
              </div>

              {/* Tags List */}
              {product.tags && product.tags.length > 0 && (
                <div className="pt-2">
                  <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider block mb-2">
                    Features & Keywords
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {product.tags.map((tag) => (
                      <span
                        key={tag}
                        className="inline-flex items-center gap-1 text-xs text-slate-600 bg-slate-100 px-2.5 py-1 rounded-lg"
                      >
                        <Tag className="w-3 h-3 text-slate-400" />
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* User 1-5 Star Interactive Rating */}
              <div className="pt-3 pb-1 border-t border-slate-100 flex items-center justify-between">
                <div>
                  <span className="text-xs font-semibold text-slate-700 block">
                    Your Rating for AI Taste Profile:
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {product.user_rating
                      ? `You rated this ${product.user_rating} star${product.user_rating > 1 ? 's' : ''}`
                      : 'Click stars to rate and guide recommendations'}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                  {[1, 2, 3, 4, 5].map((star) => {
                    const isFilled =
                      (hoverRating !== null && star <= hoverRating) ||
                      (hoverRating === null && (product.user_rating ?? 0) >= star);

                    return (
                      <button
                        key={star}
                        type="button"
                        onMouseEnter={() => setHoverRating(star)}
                        onMouseLeave={() => setHoverRating(null)}
                        onClick={() => handleStarClick(star)}
                        className="p-1 text-slate-300 hover:text-amber-400 transition-colors"
                        title="Click to rate - click again to clear"
                      >
                        <Star
                          className={`w-5 h-5 ${
                            isFilled ? 'text-amber-400 fill-amber-400' : 'text-slate-300'
                          }`}
                        />
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Bottom Actions Bar: Focused strictly on Like / Favorites & Dismiss */}
            <div className="pt-4 border-t border-slate-100 flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={onClose}
                className="px-5 py-3 rounded-2xl font-medium text-sm text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors"
              >
                Close
              </button>

              <button
                type="button"
                onClick={handleLike}
                disabled={isLiking}
                className={`flex-1 py-3 px-6 rounded-2xl font-bold text-sm flex items-center justify-center gap-2 transition-all shadow-sm ${
                  product.is_liked
                    ? 'bg-rose-50 border border-rose-200 text-rose-600 hover:bg-rose-100'
                    : 'bg-rose-600 hover:bg-rose-700 text-white shadow-rose-600/20 active:scale-98'
                }`}
              >
                <Heart
                  className={`w-4 h-4 ${
                    product.is_liked ? 'fill-rose-500 text-rose-500' : 'fill-white text-white'
                  }`}
                />
                <span>
                  {product.is_liked ? 'Liked (In AI Profile)' : 'Like to Guide AI Recommendations'}
                </span>
              </button>
            </div>
          </div>

          {/* Also-Liked Co-Engagement Recommendations */}
          <div className="md:col-span-2 p-6 sm:p-8 bg-slate-50/80 border-t border-slate-200">
            <div className="flex items-center gap-2 mb-4">
              <Users className="w-4 h-4 text-purple-600" />
              <h3 className="text-xs uppercase tracking-wider font-bold text-slate-800">
                {alsoLiked?.source === 'category_fallback'
                  ? `More from ${product.category}`
                  : 'Users who liked this also liked'}
              </h3>
            </div>

            {isAlsoLikedLoading ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {[1, 2, 3, 4].map((i) => (
                  <div
                    key={i}
                    className="bg-white p-3 rounded-2xl border border-slate-200 animate-pulse"
                  >
                    <div className="w-full h-24 bg-slate-100 rounded-xl mb-2" />
                    <div className="h-3 bg-slate-200 rounded w-3/4 mb-1" />
                    <div className="h-3 bg-slate-100 rounded w-1/2" />
                  </div>
                ))}
              </div>
            ) : alsoLikedError ? (
              <div className="flex items-center justify-between p-3.5 bg-red-50 border border-red-200 rounded-2xl text-xs text-red-800">
                <div className="flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
                  <span>Failed to load related products: {alsoLikedError}</span>
                </div>
                <button
                  type="button"
                  onClick={() => product && fetchAlsoLiked(product.id)}
                  className="flex items-center gap-1 font-semibold text-red-700 hover:text-red-900 underline ml-2 shrink-0"
                >
                  <RefreshCw className="w-3 h-3" />
                  Try again
                </button>
              </div>
            ) : alsoLiked && alsoLiked.items.length > 0 ? (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {alsoLiked.items.map((item) => (
                  <div
                    key={item.id}
                    onClick={() => onSelectProduct?.(item)}
                    className="group bg-white hover:bg-slate-50 border border-slate-200 hover:border-purple-300 rounded-2xl p-3 flex flex-col justify-between transition-all shadow-xs hover:shadow-sm cursor-pointer"
                  >
                    <div>
                      <div className="relative w-full h-24 rounded-xl overflow-hidden mb-2 bg-slate-50 border border-slate-100 flex items-center justify-center">
                        <img
                          src={item.image_url || `/products/product-${item.id}.svg`}
                          alt={item.title}
                          className="w-full h-full object-contain p-2 group-hover:scale-105 transition-transform"
                          onError={(e) => {
                            const target = e.target as HTMLImageElement;
                            const fallback = `/products/product-${item.id}.svg`;
                            if (!target.src.endsWith(fallback)) {
                              target.src = fallback;
                            }
                          }}
                        />
                      </div>
                      <h4 className="text-xs font-bold text-slate-800 line-clamp-1 group-hover:text-purple-600 transition-colors">
                        {item.title}
                      </h4>
                      <p className="text-xs font-extrabold text-slate-900 mt-0.5">
                        ${item.price.toFixed(2)}
                      </p>
                    </div>

                    {item.also_liked_by > 0 ? (
                      <span className="mt-2 text-[10px] font-semibold text-purple-700 bg-purple-50 border border-purple-200/60 px-2 py-0.5 rounded-md inline-block text-center">
                        Liked by {item.also_liked_by} similar shopper{item.also_liked_by > 1 ? 's' : ''}
                      </span>
                    ) : (
                      <span className="mt-2 text-[10px] text-slate-400 font-medium">
                        {item.category}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400">No related products found.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
