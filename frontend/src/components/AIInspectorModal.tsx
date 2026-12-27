import React, { useState, useEffect } from 'react';
import {
  X,
  Bot,
  Sparkles,
  Terminal,
  Cpu,
  Clock,
  CheckCircle2,
  Copy,
  Check,
  FileCode,
  UserCheck,
  Lightbulb,
} from 'lucide-react';
import type { AIMetadata, RecommendationItem } from '../types';

interface AIInspectorModalProps {
  isOpen: boolean;
  onClose: () => void;
  metadata: AIMetadata | null;
  recommendations: RecommendationItem[];
}

export const AIInspectorModal: React.FC<AIInspectorModalProps> = ({
  isOpen,
  onClose,
  metadata,
  recommendations,
}) => {
  const [activeTab, setActiveTab] = useState<'recommendations' | 'raw' | 'profile' | 'prompt'>(
    'recommendations'
  );
  const [copied, setCopied] = useState(false);

  // Keyboard shortcut: close with Escape
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    if (isOpen) {
      window.addEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'hidden';
    }
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = 'unset';
    };
  }, [isOpen, onClose]);

  if (!isOpen || !metadata) return null;

  const isGeminiLive = metadata.source === 'gemini';

  const handleCopyRaw = () => {
    if (metadata.raw_response) {
      navigator.clipboard.writeText(metadata.raw_response);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 bg-slate-950/80 backdrop-blur-md animate-fade-in">
      <div
        className="relative w-full max-w-4xl max-h-[90vh] bg-slate-900 border border-slate-700/80 rounded-3xl shadow-2xl overflow-hidden flex flex-col text-slate-100"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Ambient Top Glow */}
        <div className="absolute top-0 inset-x-0 h-1 bg-gradient-to-r from-purple-500 via-brand-500 to-indigo-500" />

        {/* Modal Header */}
        <div className="p-5 sm:p-6 border-b border-slate-800 bg-slate-900/90 flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-2xl bg-gradient-to-br from-purple-500/20 to-brand-500/20 border border-purple-500/30 text-purple-300 shadow-inner">
              <Bot className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg sm:text-xl font-bold tracking-tight text-white">
                  AI Recommender Inspector
                </h2>
                <span
                  className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider flex items-center gap-1 ${
                    isGeminiLive
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                      : 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30'
                  }`}
                >
                  <Cpu className="w-3 h-3" />
                  {isGeminiLive ? 'Google Gemini Live' : 'Heuristic Engine'}
                </span>
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700 flex items-center gap-1">
                  <Clock className="w-3 h-3 text-purple-400" />
                  {metadata.latency_ms}ms
                </span>
              </div>
              <p className="text-xs sm:text-sm text-slate-400 mt-1">
                {metadata.summary || 'Real-time telemetry and decision log for current session recommendations.'}
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
            title="Close Inspector (Esc)"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Telemetry KPI Ribbon */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 px-5 py-3 bg-slate-950/60 border-b border-slate-800 text-xs">
          <div className="p-2 rounded-xl bg-slate-900/60 border border-slate-800/80">
            <span className="text-slate-400 block text-[10px] uppercase font-semibold">Engine / Model</span>
            <span className="font-semibold text-white truncate block">{metadata.model}</span>
          </div>
          <div className="p-2 rounded-xl bg-slate-900/60 border border-slate-800/80">
            <span className="text-slate-400 block text-[10px] uppercase font-semibold">Ingested Profile</span>
            <span className="font-semibold text-purple-300">
              {metadata.user_profile.length} liked product{metadata.user_profile.length !== 1 ? 's' : ''}
            </span>
          </div>
          <div className="p-2 rounded-xl bg-slate-900/60 border border-slate-800/80">
            <span className="text-slate-400 block text-[10px] uppercase font-semibold">Candidates Scanned</span>
            <span className="font-semibold text-brand-300">{metadata.candidate_count} items</span>
          </div>
          <div className="p-2 rounded-xl bg-slate-900/60 border border-slate-800/80">
            <span className="text-slate-400 block text-[10px] uppercase font-semibold">Generated Recs</span>
            <span className="font-semibold text-emerald-300">{recommendations.length} recommendations</span>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="flex border-b border-slate-800 bg-slate-900 px-5 gap-2 overflow-x-auto scrollbar-none">
          <button
            onClick={() => setActiveTab('recommendations')}
            className={`flex items-center gap-2 py-3 px-3 text-xs sm:text-sm font-semibold border-b-2 transition-colors whitespace-nowrap ${
              activeTab === 'recommendations'
                ? 'border-purple-400 text-purple-300'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Lightbulb className="w-4 h-4" />
            AI Reasoning & Recommendations
          </button>

          <button
            onClick={() => setActiveTab('raw')}
            className={`flex items-center gap-2 py-3 px-3 text-xs sm:text-sm font-semibold border-b-2 transition-colors whitespace-nowrap ${
              activeTab === 'raw'
                ? 'border-purple-400 text-purple-300'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <FileCode className="w-4 h-4" />
            Raw AI Output (JSON)
          </button>

          <button
            onClick={() => setActiveTab('profile')}
            className={`flex items-center gap-2 py-3 px-3 text-xs sm:text-sm font-semibold border-b-2 transition-colors whitespace-nowrap ${
              activeTab === 'profile'
                ? 'border-purple-400 text-purple-300'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <UserCheck className="w-4 h-4" />
            Ingested User Vector ({metadata.user_profile.length})
          </button>

          <button
            onClick={() => setActiveTab('prompt')}
            className={`flex items-center gap-2 py-3 px-3 text-xs sm:text-sm font-semibold border-b-2 transition-colors whitespace-nowrap ${
              activeTab === 'prompt'
                ? 'border-purple-400 text-purple-300'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <Terminal className="w-4 h-4" />
            Prompt & Instructions
          </button>
        </div>

        {/* Modal Tab Content Area */}
        <div className="p-5 sm:p-6 overflow-y-auto flex-1 bg-slate-950/40">
          {/* TAB 1: AI Reasoning & Recommendations */}
          {activeTab === 'recommendations' && (
            <div className="space-y-4">
              <div className="text-xs text-slate-400 flex items-center justify-between">
                <span>The AI selected {recommendations.length} products with these personalized rationales:</span>
                <span className="text-purple-400 font-mono text-[11px]">Timestamp: {new Date(metadata.generated_at).toLocaleTimeString()}</span>
              </div>

              <div className="grid grid-cols-1 gap-3">
                {recommendations.map((item, idx) => (
                  <div
                    key={item.id}
                    className="p-4 rounded-2xl bg-slate-900 border border-slate-800 hover:border-slate-700 transition-all flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4"
                  >
                    <div className="flex items-center gap-3.5">
                      <div className="w-12 h-12 rounded-xl bg-slate-800 border border-slate-700 overflow-hidden flex-shrink-0 flex items-center justify-center">
                        <img
                          src={item.image_url}
                          alt={item.title}
                          className="w-full h-full object-cover"
                        />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-purple-400">#{idx + 1}</span>
                          <h4 className="text-sm font-bold text-white">{item.title}</h4>
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-400 uppercase font-semibold">
                            {item.category}
                          </span>
                        </div>
                        <div className="mt-1.5 flex items-start gap-1.5 text-xs text-purple-200 bg-purple-950/40 border border-purple-800/40 rounded-xl px-3 py-1.5">
                          <Sparkles className="w-3.5 h-3.5 text-purple-400 flex-shrink-0 mt-0.5" />
                          <span><strong>AI Rationale:</strong> {item.reason}</span>
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center sm:flex-col items-end gap-2 flex-shrink-0 text-right">
                      <span className="text-base font-bold text-white">${item.price.toFixed(2)}</span>
                      {item.ranked_by === 'heuristic' && (
                        <span className="text-[10px] text-amber-300 font-semibold bg-amber-950/40 px-2 py-0.5 rounded-md border border-amber-800/40">
                          heuristic pick
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* TAB 2: Raw AI Output (JSON) */}
          {activeTab === 'raw' && (
            <div className="space-y-3">
              {!metadata.raw_response ? (
                <div className="p-8 text-center text-slate-400 bg-slate-900 rounded-2xl border border-slate-800">
                  <Terminal className="w-8 h-8 text-purple-400 mx-auto mb-2 opacity-60" />
                  <p className="text-sm font-medium text-slate-300">
                    Prompt details hidden (set DEBUG_AI=true on the backend to inspect)
                  </p>
                </div>
              ) : (
                <>
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Exact payload returned by the recommendation service:</span>
                    <button
                      onClick={handleCopyRaw}
                      className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-medium transition-colors"
                    >
                      {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                      <span>{copied ? 'Copied JSON' : 'Copy Payload'}</span>
                    </button>
                  </div>

                  <div className="rounded-2xl bg-slate-950 border border-slate-800 p-4 overflow-x-auto font-mono text-xs text-emerald-400 leading-relaxed max-h-[50vh]">
                    <pre>{metadata.raw_response}</pre>
                  </div>
                </>
              )}
            </div>
          )}

          {/* TAB 3: Ingested User Profile Vector */}
          {activeTab === 'profile' && (
            <div className="space-y-3">
              <p className="text-xs text-slate-400">
                The AI was provided with your active session preferences ({metadata.user_profile.length} product(s)):
              </p>

              {metadata.user_profile.length === 0 ? (
                <div className="text-center py-8 text-slate-500 text-sm">
                  No liked products yet in this session. The system is operating in Cold-Start mode.
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {metadata.user_profile.map((p) => (
                    <div
                      key={p.id}
                      className="p-3.5 rounded-xl bg-slate-900 border border-slate-800 flex flex-col justify-between"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span className="text-[10px] text-purple-400 font-mono font-bold block">
                            PRODUCT ID: #{p.id}
                          </span>
                          <h5 className="text-sm font-semibold text-white mt-0.5">{p.title}</h5>
                        </div>
                        {p.user_rating && (
                          <span className="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/30 text-[11px] font-bold">
                            {p.user_rating}★
                          </span>
                        )}
                      </div>

                      <div className="mt-3 flex flex-wrap gap-1">
                        <span className="text-[10px] font-medium px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                          {p.category}
                        </span>
                        {p.tags?.map((t) => (
                          <span
                            key={t}
                            className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-slate-950 text-slate-400 border border-slate-800"
                          >
                            #{t}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 4: Prompt & Instructions */}
          {activeTab === 'prompt' && (
            <div className="space-y-3">
              {!metadata.prompt_used ? (
                <div className="p-8 text-center text-slate-400 bg-slate-900 rounded-2xl border border-slate-800">
                  <Terminal className="w-8 h-8 text-purple-400 mx-auto mb-2 opacity-60" />
                  <p className="text-sm font-medium text-slate-300">
                    Prompt details hidden (set DEBUG_AI=true on the backend to inspect)
                  </p>
                </div>
              ) : (
                <>
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Exact prompt template formatted and submitted to the model:</span>
                  </div>

                  <div className="rounded-2xl bg-slate-950 border border-slate-800 p-4 overflow-x-auto font-mono text-xs text-indigo-300 leading-relaxed max-h-[50vh] whitespace-pre-wrap">
                    {metadata.prompt_used}
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="p-4 border-t border-slate-800 bg-slate-900/80 flex items-center justify-between text-xs text-slate-400">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            <span>Grounded in catalog candidates; unknown IDs dropped.</span>
          </div>
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white font-semibold transition-colors shadow-md"
          >
            Done Inspecting
          </button>
        </div>
      </div>
    </div>
  );
};
