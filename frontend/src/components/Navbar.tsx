import React from 'react';
import { Sparkles, Heart, Key, ShoppingBag, Search } from 'lucide-react';

interface NavbarProps {
  likedCount: number;
  sessionId: string;
  displayName?: string | null;
  onOpenSessionDrawer: () => void;
  onScrollToRecommendations: () => void;
  searchQuery: string;
  onSearchChange: (q: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  likedCount,
  sessionId,
  displayName,
  onOpenSessionDrawer,
  onScrollToRecommendations,
  searchQuery,
  onSearchChange,
}) => {
  const displayLabel = displayName || (sessionId ? `${sessionId.slice(0, 8)}...` : 'Loading...');

  return (
    <header className="sticky top-0 z-40 bg-white/90 backdrop-blur-md border-b border-slate-200 transition-all">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* Brand Logo */}
        <div className="flex items-center gap-2 cursor-pointer select-none" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>
          <div className="h-10 w-10 rounded-xl bg-gradient-to-tr from-brand-600 via-indigo-600 to-purple-600 flex items-center justify-center text-white shadow-md shadow-brand-500/20">
            <ShoppingBag className="w-5 h-5" />
          </div>
          <div>
            <span className="text-xl font-bold bg-gradient-to-r from-slate-900 via-brand-700 to-indigo-700 bg-clip-text text-transparent">
              NovaCommerce
            </span>
            <span className="hidden sm:inline-block ml-1.5 text-xs font-semibold px-1.5 py-0.5 rounded-md bg-purple-100 text-purple-700">
              Gemini AI
            </span>
          </div>
        </div>

        {/* Search Bar */}
        <div className="flex-1 max-w-md hidden md:block">
          <div className="relative">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search products, headphones, coffee, yoga..."
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              className="w-full pl-10 pr-4 py-2 bg-slate-100 hover:bg-slate-200/80 focus:bg-white text-sm rounded-full border border-transparent focus:border-brand-500 focus:ring-2 focus:ring-brand-100 transition-all outline-none"
            />
            {searchQuery && (
              <button
                onClick={() => onSearchChange('')}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-slate-400 hover:text-slate-600 font-bold px-1"
              >
                ✕
              </button>
            )}
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center gap-2.5">
          {/* AI Recommendations Quick Link */}
          <button
            onClick={onScrollToRecommendations}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs sm:text-sm font-medium text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-full border border-indigo-200/60 transition-all shadow-sm"
            title="View AI Recommendations"
          >
            <Sparkles className="w-4 h-4 text-indigo-600 animate-pulse" />
            <span className="hidden sm:inline">AI Picks</span>
          </button>

          {/* Liked Items Indicator */}
          <button
            onClick={onOpenSessionDrawer}
            className="relative p-2 text-slate-600 hover:text-rose-600 hover:bg-rose-50 rounded-full transition-all"
            title="Liked Products"
          >
            <Heart className={`w-5 h-5 ${likedCount > 0 ? 'text-rose-500 fill-rose-500' : ''}`} />
            {likedCount > 0 && (
              <span className="absolute -top-1 -right-1 bg-rose-500 text-white text-[10px] font-bold h-5 w-5 rounded-full flex items-center justify-center ring-2 ring-white animate-bounce">
                {likedCount}
              </span>
            )}
          </button>

          {/* Active Session Button */}
          <button
            onClick={onOpenSessionDrawer}
            className="flex items-center gap-2 pl-2.5 pr-3 py-1.5 text-xs font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-full border border-slate-200 transition-all"
            title="Inspect or manage anonymous session"
          >
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping" />
            <Key className="w-3.5 h-3.5 text-slate-500" />
            <span className="font-mono text-[11px] max-w-[120px] truncate">{displayLabel}</span>
          </button>
        </div>
      </div>

      {/* Mobile Search Input */}
      <div className="md:hidden px-4 pb-3">
        <div className="relative">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search products..."
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-full pl-10 pr-4 py-2 bg-slate-100 text-sm rounded-full border border-transparent focus:bg-white focus:border-brand-500 outline-none"
          />
        </div>
      </div>
    </header>
  );
};
