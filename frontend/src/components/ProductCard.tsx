import React, { useState } from 'react';
import { Heart, Star, Tag, Eye } from 'lucide-react';
import type { Product } from '../types';

interface ProductCardProps {
  product: Product;
  onLikeToggle: (productId: number, newLikedState: boolean) => Promise<void>;
  onRate: (productId: number, rating: number | null) => Promise<void>;
  onProductClick?: (product: Product) => void;
}

export const ProductCard: React.FC<ProductCardProps> = ({
  product,
  onLikeToggle,
  onRate,
  onProductClick,
}) => {
  const [isLiking, setIsLiking] = useState(false);
  const [hoverRating, setHoverRating] = useState<number | null>(null);

  const handleLike = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isLiking) return;
    try {
      setIsLiking(true);
      await onLikeToggle(product.id, !product.is_liked);
    } finally {
      setIsLiking(false);
    }
  };

  const handleStarClick = async (star: number, e: React.MouseEvent) => {
    e.stopPropagation();
    const newRating = product.user_rating === star ? null : star;
    await onRate(product.id, newRating);
  };

  const handleCardClick = () => {
    if (onProductClick) {
      onProductClick(product);
    }
  };

  return (
    <div
      onClick={handleCardClick}
      className="group bg-white rounded-2xl border border-slate-200/80 shadow-sm hover:shadow-xl hover:border-brand-300 transition-all duration-300 flex flex-col overflow-hidden relative cursor-pointer active:scale-[0.99]"
      title="Click to view full specifications and details"
    >
      {/* Product Image Container */}
      <div className="relative w-full pt-[75%] overflow-hidden bg-slate-100">
        <img
          src={product.image_url || `/products/product-${product.id}.svg`}
          alt={product.title}
          loading="lazy"
          className="absolute inset-0 w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
          onError={(e) => {
            const target = e.target as HTMLImageElement;
            const fallback = `/products/product-${product.id}.svg`;
            if (!target.src.endsWith(fallback)) {
              target.src = fallback;
            }
          }}
        />

        {/* Quick View Hover Overlay */}
        <div className="absolute inset-0 bg-slate-900/35 opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex items-center justify-center pointer-events-none">
          <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white/95 text-slate-900 text-xs font-semibold shadow-xl backdrop-blur-md transform translate-y-2 group-hover:translate-y-0 transition-transform duration-300">
            <Eye className="w-3.5 h-3.5 text-brand-600" />
            Inspect Specs
          </span>
        </div>

        {/* Category Pill */}
        <span className="absolute top-3 left-3 bg-slate-900/80 backdrop-blur-md text-white text-[11px] font-medium px-2.5 py-1 rounded-full shadow-sm z-10">
          {product.category}
        </span>

        {/* Like Button */}
        <button
          onClick={handleLike}
          disabled={isLiking}
          className={`absolute top-3 right-3 p-2.5 rounded-full backdrop-blur-md transition-all duration-200 shadow-sm z-10 ${
            product.is_liked
              ? 'bg-rose-500 text-white scale-110 shadow-rose-500/30'
              : 'bg-white/85 text-slate-600 hover:text-rose-500 hover:bg-white hover:scale-110'
          }`}
          title={product.is_liked ? 'Unlike product' : 'Like product to get AI recommendations'}
        >
          <Heart
            className={`w-4 h-4 transition-transform ${
              product.is_liked ? 'fill-white stroke-white animate-pulse' : ''
            }`}
          />
        </button>
      </div>

      {/* Product Details */}
      <div className="p-4 sm:p-5 flex-1 flex flex-col justify-between">
        <div>
          {/* Brand Name */}
          {product.brand && (
            <span className="text-[10px] font-bold text-brand-600 uppercase tracking-wider block mb-0.5">
              {product.brand}
            </span>
          )}

          {/* Full Title (Allows up to 2 lines without harsh cutoffs) */}
          <h3
            className="text-sm sm:text-base font-semibold text-slate-800 line-clamp-2 leading-snug group-hover:text-brand-600 transition-colors mb-1.5"
            title={product.title}
          >
            {product.title}
          </h3>

          {/* Star Rating Summary */}
          <div className="flex items-center gap-1.5 mb-2">
            <div className="flex items-center text-amber-400">
              <Star className="w-3.5 h-3.5 fill-amber-400" />
            </div>
            <span className="text-xs font-bold text-slate-700">
              {product.rating.toFixed(1)}
            </span>
            <span className="text-[11px] text-slate-400">
              ({product.rating_count} reviews)
            </span>
          </div>

          {/* Description */}
          <p className="text-xs text-slate-500 line-clamp-2 mb-3 leading-relaxed">
            {product.description}
          </p>

          {/* Tags */}
          {product.tags && product.tags.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-3.5">
              {product.tags.slice(0, 3).map((tag) => (
                <span
                  key={tag}
                  className="inline-flex items-center gap-1 text-[10px] text-slate-600 bg-slate-100 px-2 py-0.5 rounded-md"
                >
                  <Tag className="w-2.5 h-2.5 text-slate-400" />
                  {tag}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Price & Rating Interaction Footer */}
        <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
          <div>
            <span className="text-[10px] text-slate-400 block font-medium uppercase tracking-wider">
              Price
            </span>
            <span className="text-lg font-bold text-slate-900 tracking-tight">
              ${product.price.toFixed(2)}
            </span>
          </div>

          {/* User 1-5 Star Rating Action */}
          <div className="flex flex-col items-end">
            <span className="text-[10px] text-slate-400 uppercase tracking-wider font-semibold mb-0.5">
              {product.user_rating ? `You: ${product.user_rating}★` : 'Rate'}
            </span>
            <div className="flex items-center gap-0.5">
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
                    onClick={(e) => handleStarClick(star, e)}
                    className="p-0.5 text-slate-300 hover:text-amber-400 transition-colors"
                    title="Click to rate - click again to clear"
                  >
                    <Star
                      className={`w-3.5 h-3.5 ${
                        isFilled ? 'text-amber-400 fill-amber-400' : 'text-slate-300'
                      }`}
                    />
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
