import React, { useState, useEffect, useCallback } from 'react';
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
  History as HistoryIcon,
  Layers,
  Sparkles,
  Edit2,
  Clock,
  ArrowRight,
  AlertCircle,
  RefreshCw,
} from 'lucide-react';
import type { SessionData, Product, SessionHistoryResponse, ClientSessionItem } from '../types';
import { api, friendlyMessage } from '../services/api';
import { useToast } from './Toast';

interface SessionDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  sessionData: SessionData | null;
  onResetSession: () => Promise<void>;
  onSwitchSession: (sessionId: string) => Promise<void>;
  onUnlikeProduct: (productId: number) => Promise<void>;
  onCreateNewSession: () => Promise<void>;
  onUpdateDisplayName: (name: string) => Promise<void>;
  onProductClick?: (product: Product) => void;
}

export const SessionDrawer: React.FC<SessionDrawerProps> = ({
  isOpen,
  onClose,
  sessionData,
  onResetSession,
  onSwitchSession,
  onUnlikeProduct,
  onCreateNewSession,
  onUpdateDisplayName,
  onProductClick,
}) => {
  const [activeTab, setActiveTab] = useState<'overview' | 'history' | 'sessions'>('overview');

  // Overview tab state
  const [copied, setCopied] = useState(false);
  const [customSessionId, setCustomSessionId] = useState('');
  const [isResetting, setIsResetting] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const [isEditingName, setIsEditingName] = useState(false);
  const [displayNameInput, setDisplayNameInput] = useState('');

  // History tab state
  const [historyData, setHistoryData] = useState<SessionHistoryResponse | null>(null);
  const [historyPage, setHistoryPage] = useState(1);
  const [isHistoryLoading, setIsHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  // Sessions list tab state
  const [clientSessions, setClientSessions] = useState<ClientSessionItem[]>([]);
  const [isSessionsLoading, setIsSessionsLoading] = useState(false);
  const [sessionsError, setSessionsError] = useState<string | null>(null);

  const { toast } = useToast();

  // Sync display name input with active session data
  useEffect(() => {
    if (sessionData) {
      setDisplayNameInput(sessionData.display_name || '');
    }
  }, [sessionData]);

  // Load history when history tab is active
  const loadHistory = useCallback(async (page = 1) => {
    if (!sessionData?.id) return;
    setIsHistoryLoading(true);
    setHistoryError(null);
    try {
      const res = await api.getSessionHistory(page, 5);
      setHistoryData(res);
      setHistoryPage(page);
    } catch (err) {
      console.error('Failed to load session history:', err);
      const msg = friendlyMessage(err);
      setHistoryError(msg);
      toast.error(`Failed to load history: ${msg}`);
    } finally {
      setIsHistoryLoading(false);
    }
  }, [sessionData?.id, toast]);

  // Load client sessions when sessions tab is active
  const loadClientSessions = useCallback(async () => {
    setIsSessionsLoading(true);
    setSessionsError(null);
    try {
      const sessions = await api.listMySessions();
      setClientSessions(sessions);
    } catch (err) {
      console.error('Failed to load client sessions:', err);
      const msg = friendlyMessage(err);
      setSessionsError(msg);
      toast.error(`Failed to load sessions: ${msg}`);
    } finally {
      setIsSessionsLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    if (!isOpen) return;
    if (activeTab === 'history') {
      loadHistory(1);
    } else if (activeTab === 'sessions') {
      loadClientSessions();
    }
  }, [isOpen, activeTab, loadHistory, loadClientSessions]);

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

  const handleSaveDisplayName = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await onUpdateDisplayName(displayNameInput);
      setIsEditingName(false);
    } catch (err) {
      console.error('Failed to update display name:', err);
    }
  };

  const handleCreateNew = async () => {
    setSwitchError(null);
    try {
      await onCreateNewSession();
    } catch (err) {
      setSwitchError(err instanceof Error ? err.message : 'Failed to create session');
    }
  };

  const handleReset = async () => {
    if (confirm('Are you sure you want to reset this session? All likes, ratings, and recommendation history will be cleared.')) {
      setIsResetting(true);
      try {
        await onResetSession();
        if (activeTab === 'history') {
          await loadHistory(1);
        }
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
                <p className="text-xs text-slate-500">View history, manage sessions & inspect state</p>
              </div>
            </div>
            <button
              onClick={onClose}
              className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Navigation Tabs */}
          <div className="flex border-b border-slate-200 bg-slate-50 px-5 pt-2 gap-1">
            <button
              onClick={() => setActiveTab('overview')}
              className={`flex items-center gap-1.5 pb-2.5 px-3 text-xs font-semibold border-b-2 transition-colors ${
                activeTab === 'overview'
                  ? 'border-brand-600 text-brand-600'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Key className="w-3.5 h-3.5" />
              <span>Overview</span>
            </button>

            <button
              onClick={() => setActiveTab('history')}
              className={`flex items-center gap-1.5 pb-2.5 px-3 text-xs font-semibold border-b-2 transition-colors ${
                activeTab === 'history'
                  ? 'border-brand-600 text-brand-600'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <HistoryIcon className="w-3.5 h-3.5" />
              <span>AI History</span>
            </button>

            <button
              onClick={() => setActiveTab('sessions')}
              className={`flex items-center gap-1.5 pb-2.5 px-3 text-xs font-semibold border-b-2 transition-colors ${
                activeTab === 'sessions'
                  ? 'border-brand-600 text-brand-600'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              <Layers className="w-3.5 h-3.5" />
              <span>My Sessions</span>
            </button>
          </div>

          {/* Tab 1: Overview */}
          {activeTab === 'overview' && (
            <div className="flex-1 overflow-y-auto p-5 space-y-6">
              {/* Active Session Info Card */}
              <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 space-y-3">
                {/* Display Name Section */}
                <div className="flex items-center justify-between">
                  <div className="flex-1 mr-2">
                    {isEditingName ? (
                      <form onSubmit={handleSaveDisplayName} className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={displayNameInput}
                          onChange={(e) => setDisplayNameInput(e.target.value)}
                          placeholder="Session label..."
                          maxLength={60}
                          className="px-2 py-1 text-xs bg-white border border-brand-300 rounded-lg outline-none focus:ring-1 focus:ring-brand-500 w-full font-medium"
                          autoFocus
                        />
                        <button
                          type="submit"
                          className="px-2 py-1 bg-brand-600 text-white rounded-lg text-xs font-semibold"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => setIsEditingName(false)}
                          className="px-1.5 py-1 text-slate-400 hover:text-slate-600 text-xs"
                        >
                          ✕
                        </button>
                      </form>
                    ) : (
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-bold text-slate-800 truncate">
                          {sessionData?.display_name || 'Unnamed Session'}
                        </span>
                        <button
                          onClick={() => setIsEditingName(true)}
                          className="p-1 text-slate-400 hover:text-brand-600 rounded transition-colors"
                          title="Edit session name"
                        >
                          <Edit2 className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                  </div>

                  <button
                    onClick={handleCopy}
                    className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700 bg-white border border-slate-200 px-2 py-1 rounded-md shadow-2xs transition-all shrink-0"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                    <span>{copied ? 'Copied' : 'Copy UUID'}</span>
                  </button>
                </div>

                <div className="p-2.5 bg-white border border-slate-200 rounded-xl font-mono text-xs text-slate-800 break-all select-all">
                  {sessionData?.id || 'No active session'}
                </div>

                <div className="flex items-center justify-between text-xs text-slate-500 pt-1">
                  <span>Interactions: <strong className="text-slate-800">{sessionData?.total_interactions ?? 0}</strong></span>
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
          )}

          {/* Tab 2: AI History */}
          {activeTab === 'history' && (
            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-bold text-slate-900">Recommendation Run Log</h4>
                  <p className="text-xs text-slate-500">Historical AI recommendation generation runs</p>
                </div>
                <span className="text-xs font-semibold text-slate-500">
                  {historyData ? `${historyData.total} runs` : ''}
                </span>
              </div>

              {historyError ? (
                <div className="p-3.5 bg-red-50 border border-red-200 rounded-2xl flex items-center justify-between text-xs text-red-800">
                  <div className="flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
                    <span>{historyError}</span>
                  </div>
                  <button
                    onClick={() => loadHistory(historyPage)}
                    className="flex items-center gap-1 font-semibold text-red-700 hover:text-red-900 underline ml-2 shrink-0"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Try again
                  </button>
                </div>
              ) : isHistoryLoading ? (
                <div className="space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-2xl animate-pulse space-y-2">
                      <div className="h-4 bg-slate-200 rounded w-1/3" />
                      <div className="h-3 bg-slate-200 rounded w-1/2" />
                      <div className="h-10 bg-slate-200 rounded" />
                    </div>
                  ))}
                </div>
              ) : historyData && historyData.items.length > 0 ? (
                <div className="space-y-4">
                  {historyData.items.map((log) => (
                    <div
                      key={log.id}
                      className="p-4 bg-slate-50 border border-slate-200 rounded-2xl space-y-3 hover:border-slate-300 transition-all"
                    >
                      <div className="flex items-center justify-between text-[11px] text-slate-500">
                        <span className="flex items-center gap-1">
                          <Clock className="w-3.5 h-3.5 text-slate-400" />
                          <span>{log.created_at ? new Date(log.created_at).toLocaleString() : 'Just now'}</span>
                        </span>
                        <div className="flex items-center gap-1.5">
                          <span className="px-2 py-0.5 rounded-full font-bold bg-purple-100 text-purple-700">
                            {log.source}
                          </span>
                          <span className="font-mono text-slate-400">
                            {log.latency_ms}ms
                          </span>
                        </div>
                      </div>

                      {log.input_products && log.input_products.length > 0 && (
                        <div className="text-xs bg-white p-2 rounded-xl border border-slate-200/80">
                          <span className="font-semibold text-slate-600">Based on: </span>
                          <span className="text-slate-800">
                            {log.input_products.map((p) => p.title).join(', ')}
                          </span>
                        </div>
                      )}

                      <div className="space-y-2">
                        <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider block">
                          Suggested Items:
                        </span>
                        {log.items.map((item) => (
                          <div
                            key={item.id}
                            className="p-2 bg-white border border-slate-200 rounded-xl text-xs space-y-1"
                          >
                            <div className="flex items-center justify-between font-semibold text-slate-800">
                              <span>{item.title}</span>
                              {item.also_liked_by > 0 && (
                                <span className="text-[10px] font-bold px-1.5 py-0.5 bg-indigo-50 text-indigo-700 rounded border border-indigo-200">
                                  👥 {item.also_liked_by} shoppers
                                </span>
                              )}
                            </div>
                            <p className="text-[11px] text-slate-500 italic">"{item.reason}"</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}

                  {/* Pagination */}
                  {historyData.total > historyData.page_size && (
                    <div className="flex items-center justify-between pt-2">
                      <button
                        disabled={historyPage <= 1}
                        onClick={() => loadHistory(historyPage - 1)}
                        className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 disabled:opacity-40 rounded-xl text-xs font-semibold text-slate-700 transition-all"
                      >
                        Previous
                      </button>
                      <span className="text-xs text-slate-500 font-medium">
                        Page {historyPage} of {Math.ceil(historyData.total / historyData.page_size)}
                      </span>
                      <button
                        disabled={historyPage >= Math.ceil(historyData.total / historyData.page_size)}
                        onClick={() => loadHistory(historyPage + 1)}
                        className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 disabled:opacity-40 rounded-xl text-xs font-semibold text-slate-700 transition-all"
                      >
                        Next
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-center py-12 bg-slate-50 rounded-2xl border border-dashed border-slate-200">
                  <Sparkles className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <p className="text-xs text-slate-600 font-semibold">No recommendation history recorded yet.</p>
                  <p className="text-[11px] text-slate-400 mt-1">Interacting with products and loading recommendations logs each AI run here.</p>
                </div>
              )}
            </div>
          )}

          {/* Tab 3: My Sessions */}
          {activeTab === 'sessions' && (
            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h4 className="text-sm font-bold text-slate-900">Your Browser Sessions</h4>
                  <p className="text-xs text-slate-500">Persistent sessions linked to this browser client</p>
                </div>
                <button
                  onClick={handleCreateNew}
                  className="flex items-center gap-1 text-xs font-bold text-brand-600 hover:text-brand-700 bg-brand-50 border border-brand-200 px-2.5 py-1.5 rounded-xl transition-colors"
                >
                  <PlusCircle className="w-3.5 h-3.5" />
                  <span>New</span>
                </button>
              </div>

              {switchError && (
                <div className="p-3 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-xl font-medium">
                  {switchError}
                </div>
              )}

              {sessionsError ? (
                <div className="p-3.5 bg-red-50 border border-red-200 rounded-2xl flex items-center justify-between text-xs text-red-800">
                  <div className="flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />
                    <span>{sessionsError}</span>
                  </div>
                  <button
                    onClick={loadClientSessions}
                    className="flex items-center gap-1 font-semibold text-red-700 hover:text-red-900 underline ml-2 shrink-0"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Try again
                  </button>
                </div>
              ) : isSessionsLoading ? (
                <div className="space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="p-3 bg-slate-50 border border-slate-200 rounded-2xl animate-pulse space-y-2">
                      <div className="h-4 bg-slate-200 rounded w-1/3" />
                      <div className="h-3 bg-slate-200 rounded w-1/2" />
                    </div>
                  ))}
                </div>
              ) : clientSessions.length > 0 ? (
                <div className="space-y-3">
                  {clientSessions.map((s) => {
                    const isCurrent = s.id === sessionData?.id;
                    return (
                      <div
                        key={s.id}
                        className={`p-3.5 rounded-2xl border transition-all ${
                          isCurrent
                            ? 'bg-brand-50/50 border-brand-300 ring-1 ring-brand-200'
                            : 'bg-slate-50 border-slate-200 hover:border-slate-300'
                        }`}
                      >
                        <div className="flex items-center justify-between mb-1.5">
                          <span className="text-xs font-bold text-slate-800 truncate">
                            {s.display_name || `${s.id.slice(0, 8)}...`}
                          </span>
                          {isCurrent ? (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-brand-600 text-white">
                              Current
                            </span>
                          ) : (
                            <button
                              onClick={async () => {
                                setSwitchError(null);
                                try {
                                  await onSwitchSession(s.id);
                                } catch (err) {
                                  setSwitchError(err instanceof Error ? err.message : 'Failed to switch session');
                                }
                              }}
                              className="px-2.5 py-1 bg-white hover:bg-slate-100 border border-slate-200 rounded-lg text-xs font-semibold text-slate-700 flex items-center gap-1 transition-all"
                            >
                              <span>Switch</span>
                              <ArrowRight className="w-3 h-3" />
                            </button>
                          )}
                        </div>

                        <div className="font-mono text-[10px] text-slate-400 truncate mb-2">
                          {s.id}
                        </div>

                        <div className="flex items-center justify-between text-[11px] text-slate-500 pt-1 border-t border-slate-200/60">
                          <span title="Liked products">❤️ {s.liked_count}</span>
                          <span title="Rated products">⭐ {s.rated_count}</span>
                          <span title="Recommendation runs">🤖 {s.recommendation_count} runs</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="text-center py-12 bg-slate-50 rounded-2xl border border-dashed border-slate-200">
                  <Layers className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <p className="text-xs text-slate-600 font-semibold">No sessions found for this browser client.</p>
                  <p className="text-[11px] text-slate-400 mt-1">Create or resume a session to get started!</p>
                </div>
              )}
            </div>
          )}

          {/* Drawer Footer */}
          <div className="p-4 border-t border-slate-200 bg-slate-50 text-[11px] text-slate-400 text-center">
            Session data is permanently saved in PostgreSQL and synced via localStorage
          </div>
        </div>
      </div>
    </div>
  );
};
