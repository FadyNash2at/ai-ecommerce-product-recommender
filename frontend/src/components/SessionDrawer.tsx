import React, { useState } from 'react';
import {
  X,
  Key,
  Copy,
  Check,
  RotateCcw,
  PlusCircle,
  Heart,
  Star,
  Trash2,
} from 'lucide-react';
import type { SessionData, Product } from '../types';
import { generateUuidV4 } from '../services/api';

interface SessionDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  sessionData: SessionData | null;
  onResetSession: () => Promise<void>;
  onSwitchSession: (sessionId: string) => Promise<void>;
  onUnlikeProduct: (productId: number) => Promise<void>;
  onProductClick?: (product: Product) => void;
}

export const SessionDrawer: React.FC<SessionDrawerProps> = ({
  isOpen,
  onClose,
  sessionData,
  onResetSession,
  onSwitchSession,
  onUnlikeProduct,
  onProductClick,
}) => {
  const [copied, setCopied] = useState(false);
  const [customSessionId, setCustomSessionId] = useState('');
  const [isResetting, setIsResetting] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleCopy = () => {
    if (sessionData?.id) {
      navigator.clipboard.writeText(sessionData.id);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleSwitchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSwitchError(null);
    const targetId = customSessionId.trim();
    if (targetId) {
      try {
        await onSwitchSession(targetId);
        setCustomSessionId('');
      } catch (err) {
        setSwitchError(err instanceof Error ? err.message : 'Invalid session ID');
      }
    }
  };

  const handleCreateNew = async () => {
    setSwitchError(null);
    try {
      const freshId = generateUuidV4();
      await onSwitchSession(freshId);
    } catch (err) {
      setSwitchError(err instanceof Error ? err.message : 'Failed to generate session ID');
    }
  };

  const handleReset = async () => {
    if (confirm('Are you sure you want to reset this session? All liked products will be cleared.')) {
      setIsResetting(true);
      try {
        await onResetSession();
      } finally {
        setIsResetting(false);
      }
    }
  };

  return (
    <div className="fixed inset-0 z-50 overflow-hidden">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-slate-900/50 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />

      <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
        <div className="w-screen max-w-md bg-white shadow-2xl flex flex-col">
          {/* Drawer Header */}
          <div className="p-5 border-b border-slate-200 flex items-center justify-between bg-slate-50/50">
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-brand-100 text-brand-700 rounded-xl">
                <Key className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">Session Manager</h3>
                <p className="text-xs text-slate-500">Inspect & switch persistent user sessions</p>
              </div>
            </div>
            <button
              onClick={onClose}
              className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Drawer Body */}
          <div className="flex-1 overflow-y-auto p-5 space-y-6">
            {/* Active Session Info Card */}
            <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                  Active Session UUID
                </span>
                <button
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700 bg-white border border-slate-200 px-2 py-1 rounded-md shadow-2xs transition-all"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>

              <div className="p-2.5 bg-white border border-slate-200 rounded-xl font-mono text-xs text-slate-800 break-all select-all">
                {sessionData?.id || 'No active session'}
              </div>

              <div className="flex items-center justify-between text-xs text-slate-500 pt-1">
                <span>Total Interactions: <strong className="text-slate-800">{sessionData?.total_interactions ?? 0}</strong></span>
                <span>Liked: <strong className="text-rose-600">{sessionData?.liked_products.length ?? 0}</strong></span>
                <span>Rated: <strong className="text-amber-600">{sessionData?.rated_products?.length ?? 0}</strong></span>
              </div>
            </div>

            {/* Session Actions */}
            <div className="grid grid-cols-2 gap-2.5">
              <button
                onClick={handleCreateNew}
                className="flex items-center justify-center gap-1.5 py-2.5 px-3 bg-brand-50 hover:bg-brand-100 text-brand-700 border border-brand-200 text-xs font-semibold rounded-xl transition-all"
              >
                <PlusCircle className="w-4 h-4" />
                <span>New Session</span>
              </button>

              <button
                onClick={handleReset}
                disabled={isResetting}
                className="flex items-center justify-center gap-1.5 py-2.5 px-3 bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold rounded-xl transition-all disabled:opacity-50"
              >
                <RotateCcw className={`w-4 h-4 ${isResetting ? 'animate-spin' : ''}`} />
                <span>Reset Likes</span>
              </button>
            </div>

            {/* Switch Session Input */}
            <form onSubmit={handleSwitchSubmit} className="space-y-2">
              <label className="text-xs font-semibold text-slate-700 block">
                Switch to Existing Session UUID:
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Paste UUID..."
                  value={customSessionId}
                  onChange={(e) => {
                    setCustomSessionId(e.target.value);
                    if (switchError) setSwitchError(null);
                  }}
                  className={`flex-1 px-3 py-2 text-xs bg-slate-50 border rounded-xl font-mono focus:bg-white outline-none transition-colors ${
                    switchError
                      ? 'border-rose-300 focus:border-rose-500'
                      : 'border-slate-200 focus:border-brand-500'
                  }`}
                />
                <button
                  type="submit"
                  disabled={!customSessionId.trim()}
                  className="px-4 py-2 bg-slate-900 hover:bg-slate-800 disabled:bg-slate-300 text-white text-xs font-semibold rounded-xl transition-all"
                >
                  Switch
                </button>
              </div>
              {switchError && (
                <p className="text-xs text-rose-600 font-medium">{switchError}</p>
              )}
            </form>

            {/* Liked Items in Session */}
            <div className="space-y-3 pt-2">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                  <Heart className="w-4 h-4 text-rose-500 fill-rose-500" />
                  <span>Liked in this Session ({sessionData?.liked_products.length ?? 0})</span>
                </h4>
              </div>

              {sessionData && sessionData.liked_products.length > 0 ? (
                <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                  {sessionData.liked_products.map((p) => (
                    <div
                      key={p.id}
                      onClick={() => {
                        onProductClick?.(p);
                        onClose();
                      }}
                      className="p-2.5 bg-slate-50 border border-slate-200/80 rounded-xl flex items-center justify-between gap-3 group hover:border-brand-300 hover:bg-white transition-all cursor-pointer"
                      title="Click to view details and specifications"
                    >
                      <img
                        src={p.image_url || `/products/product-${p.id}.svg`}
                        alt={p.title}
                        className="w-12 h-12 object-cover rounded-lg shrink-0"
                        onError={(e) => {
                          const target = e.target as HTMLImageElement;
                          const fallback = `/products/product-${p.id}.svg`;
                          if (!target.src.endsWith(fallback)) {
                            target.src = fallback;
                          }
                        }}
                      />
                      <div className="flex-1 min-w-0">
                        <h5 className="text-xs font-semibold text-slate-800 truncate group-hover:text-brand-600 transition-colors">
                          {p.title}
                        </h5>
                        <p className="text-[11px] text-slate-500 flex items-center gap-2">
                          <span>${p.price.toFixed(2)}</span>
                          <span>•</span>
                          <span className="text-slate-400">{p.category}</span>
                          {p.user_rating && (
                            <>
                              <span>•</span>
                              <span className="text-amber-500 font-bold">{p.user_rating}★</span>
                            </>
                          )}
                        </p>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onUnlikeProduct(p.id);
                        }}
                        className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors"
                        title="Remove from likes"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-8 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                  <Heart className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <p className="text-xs text-slate-500">No liked products yet in this session.</p>
                  <p className="text-[11px] text-slate-400 mt-1">Tap the heart on any item to get started!</p>
                </div>
              )}
            </div>

            {/* Rated Items in Session */}
            <div className="space-y-3 pt-2">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                  <Star className="w-4 h-4 text-amber-500 fill-amber-500" />
                  <span>Rated in this Session ({sessionData?.rated_products?.length ?? 0})</span>
                </h4>
              </div>

              {sessionData && sessionData.rated_products && sessionData.rated_products.length > 0 ? (
                <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
                  {sessionData.rated_products.map((p) => (
                    <div
                      key={p.id}
                      onClick={() => {
                        onProductClick?.(p);
                        onClose();
                      }}
                      className="p-2.5 bg-slate-50 border border-slate-200/80 rounded-xl flex items-center justify-between gap-3 group hover:border-brand-300 hover:bg-white transition-all cursor-pointer"
                      title="Click to view details and specifications"
                    >
                      <img
                        src={p.image_url || `/products/product-${p.id}.svg`}
                        alt={p.title}
                        className="w-12 h-12 object-cover rounded-lg shrink-0"
                        onError={(e) => {
                          const target = e.target as HTMLImageElement;
                          const fallback = `/products/product-${p.id}.svg`;
                          if (!target.src.endsWith(fallback)) {
                            target.src = fallback;
                          }
                        }}
                      />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-1.5">
                          <h5 className="text-xs font-semibold text-slate-800 truncate group-hover:text-brand-600 transition-colors">
                            {p.title}
                          </h5>
                          {p.is_liked && (
                            <span title="Also liked">
                              <Heart className="w-3 h-3 text-rose-500 fill-rose-500 shrink-0" />
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-slate-500 flex items-center gap-2 mt-0.5">
                          <span>${p.price.toFixed(2)}</span>
                          <span>•</span>
                          <span className="text-slate-400">{p.category}</span>
                          {p.user_rating && (
                            <>
                              <span>•</span>
                              <span className="text-amber-500 font-bold flex items-center gap-0.5">
                                <Star className="w-3 h-3 fill-amber-500 text-amber-500" />
                                {p.user_rating}★
                              </span>
                            </>
                          )}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-center py-8 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                  <Star className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <p className="text-xs text-slate-500">No rated products yet in this session.</p>
                  <p className="text-[11px] text-slate-400 mt-1">Rate items with 1-5 stars to guide your AI recommendations!</p>
                </div>
              )}
            </div>
          </div>

          {/* Drawer Footer */}
          <div className="p-4 border-t border-slate-200 bg-slate-50 text-[11px] text-slate-400 text-center">
            Session data is permanently saved in PostgreSQL and synced via localStorage
          </div>
        </div>
      </div>
    </div>
  );
};
