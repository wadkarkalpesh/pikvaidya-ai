import React, { useState } from 'react';
import {
  Plus,
  PanelLeftClose,
  Sprout,
  MessageSquare,
  Trash2,
  Wifi,
  WifiOff,
  SlidersHorizontal,
  Search,
  Bookmark,
  X,
  LogIn,
  LogOut,
  Pencil,
  Check
} from 'lucide-react';

export default function Sidebar({
  isOpen,
  onToggle,
  lang,
  onLangChange,
  t,
  isOnline,
  threads,
  activeSessionId,
  pinnedIds = [],
  onTogglePinThread,
  onSelectThread,
  onRenameThread,
  onDeleteThread,
  onNewChat,
  memory,
  onOpenMemoryModal,
  onOpenOnboarding,
  pendingSyncCount = 0,
  authUser,
  onOpenAuthModal,
  onLogout,
  onCloseMobile
}) {
  const [searchQuery, setSearchQuery] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [editTitle, setEditTitle] = useState('');

  const handleAfterClick = (fn) => {
    if (fn) fn();
    if (onCloseMobile) onCloseMobile();
  };

  const cropLabel =
    memory?.primary_crop && memory.primary_crop !== 'auto'
      ? t[memory.primary_crop] || memory.primary_crop
      : t.autoDetect;

  const q = searchQuery.trim().toLowerCase();
  const filteredThreads = q
    ? threads.filter(
        (th) =>
          (th.title || '').toLowerCase().includes(q) ||
          (th.crop || '').toLowerCase().includes(q)
      )
    : threads;

  const pinnedSet = new Set(pinnedIds || []);
  const savedThreads = filteredThreads.filter((th) => pinnedSet.has(th.session_id));
  const recentThreads = filteredThreads.filter((th) => !pinnedSet.has(th.session_id));

  const renderThreadRow = (thread, isPinned) => {
    const isActive = thread.session_id === activeSessionId;
    const isEditing = editingId === thread.session_id;
    const commitRename = () => {
      const cleaned = editTitle.trim();
      if (cleaned && onRenameThread) {
        onRenameThread(thread.session_id, cleaned);
      }
      setEditingId(null);
    };
    return (
      <div
        key={thread.session_id}
        className={`thread-row ${isActive ? 'active' : ''}`}
      >
        {isEditing ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.25rem', width: '100%', padding: '0.25rem 0.35rem' }}>
            <input
              type="text"
              className="sidebar-search-input"
              style={{ flex: 1, padding: '0.25rem 0.45rem', fontSize: '0.8rem' }}
              value={editTitle}
              maxLength={120}
              autoFocus
              onChange={(e) => setEditTitle(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commitRename();
                if (e.key === 'Escape') setEditingId(null);
              }}
            />
            <button type="button" className="thread-pin-btn" onClick={commitRename} title={t.save} aria-label={t.save}>
              <Check size={13} />
            </button>
            <button type="button" className="thread-delete-btn" onClick={() => setEditingId(null)} title={t.cancel} aria-label={t.cancel}>
              <X size={13} />
            </button>
          </div>
        ) : (
          <>
            <button
              type="button"
              className={`history-item-btn ${isActive ? 'active' : ''}`}
              onClick={() => handleAfterClick(() => onSelectThread(thread.session_id))}
            >
              <div className="history-left">
                <MessageSquare size={14} className="thread-icon" />
                <span className="thread-title-text">{thread.title}</span>
              </div>
            </button>
            {onRenameThread && (
              <button
                type="button"
                className="thread-pin-btn"
                onClick={(e) => {
                  e.stopPropagation();
                  setEditingId(thread.session_id);
                  setEditTitle(thread.title || '');
                }}
                title={t.renameChat}
                aria-label={t.renameChat}
              >
                <Pencil size={12} />
              </button>
            )}
            {onTogglePinThread && (
              <button
                type="button"
                className={`thread-pin-btn ${isPinned ? 'pinned' : ''}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onTogglePinThread(thread.session_id);
                }}
                title={isPinned ? t.unpinChat : t.pinChat}
                aria-label={isPinned ? t.unpinChat : t.pinChat}
              >
                <Bookmark size={12} fill={isPinned ? 'currentColor' : 'none'} />
              </button>
            )}
            <button
              type="button"
              className="thread-delete-btn"
              onClick={(e) => {
                e.stopPropagation();
                onDeleteThread(thread.session_id);
              }}
              title={t.deleteChat}
              aria-label={t.deleteChat}
            >
              <Trash2 size={13} />
            </button>
          </>
        )}
      </div>
    );
  };

  return (
    <aside className={`claude-sidebar ${isOpen ? '' : 'collapsed'}`}>
      {/* Sidebar Header */}
      <div className="sidebar-header">
        <a
          href="#new"
          className="brand-link"
          onClick={(e) => {
            e.preventDefault();
            handleAfterClick(onNewChat);
          }}
        >
          <div className="brand-leaf-icon">
            <Sprout size={18} />
          </div>
          <div className="brand-title-wrap">
            <h1>{t.appTitle}</h1>
            <span>{t.appSubtitle}</span>
          </div>
        </a>
        <button
          type="button"
          className="sidebar-toggle-btn"
          onClick={onToggle}
          title="Toggle Sidebar"
          aria-label="Toggle Sidebar"
        >
          <PanelLeftClose size={18} />
        </button>
      </div>

      {/* New Chat Button */}
      <button
        type="button"
        className="new-chat-btn"
        onClick={() => handleAfterClick(onNewChat)}
      >
        <div className="new-chat-left">
          <Plus size={16} />
          <span>{t.newChat}</span>
        </div>
      </button>

      {/* Search Conversations */}
      <div className="sidebar-search-wrap">
        <Search size={14} className="sidebar-search-icon" />
        <input
          type="text"
          className="sidebar-search-input"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder={t.searchChats}
          aria-label={t.searchChats}
        />
        {searchQuery && (
          <button
            type="button"
            className="sidebar-search-clear"
            onClick={() => setSearchQuery('')}
            aria-label="Clear search"
          >
            <X size={13} />
          </button>
        )}
      </div>

      {/* Conversation History List */}
      <div className="sidebar-body">
        {savedThreads.length > 0 && (
          <div className="sidebar-threads-section" style={{ marginBottom: '0.75rem' }}>
            <div className="sidebar-section-title">{t.savedChats}</div>
            <div className="history-group">
              {savedThreads.map((thread) => renderThreadRow(thread, true))}
            </div>
          </div>
        )}

        <div className="sidebar-threads-section">
          <div className="sidebar-section-title">{t.recentChats}</div>

          <div className="history-group">
            {recentThreads.map((thread) => renderThreadRow(thread, false))}

            {filteredThreads.length === 0 && (
              <div className="sidebar-empty-note">
                {q ? t.noSearchResults : t.noChatsYet}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Sidebar Footer: My Farm & Memory + Language Switcher + Network Status */}
      <div className="sidebar-footer">
        {/* My Farm & Memory Trigger */}
        <button
          type="button"
          className="memory-footer-btn"
          onClick={() => handleAfterClick(onOpenMemoryModal)}
        >
          <div className="memory-avatar">
            {memory?.farmer_name ? memory.farmer_name.slice(0, 1).toUpperCase() : '🌾'}
          </div>
          <div className="memory-meta">
            <div className="memory-title">
              {memory?.farmer_name ? memory.farmer_name : t.farmMemoryTitle}
            </div>
            <div className="memory-sub">
              {(memory?.district || 'pune').toUpperCase()} · {cropLabel}
            </div>
          </div>
          <SlidersHorizontal size={15} className="memory-gear" />
        </button>

        {/* Maharashtra Farmer Onboarding Quick Button & Sync Status */}
        {pendingSyncCount > 0 && (
          <div style={{ fontSize: '0.75rem', padding: '0.3rem 0.5rem', color: 'var(--accent-terracotta)', fontWeight: 600 }}>
            ⏳ {t.pendingSyncLabel}: {pendingSyncCount}
          </div>
        )}
        {onOpenOnboarding && (
          <button
            type="button"
            className="topbar-btn"
            style={{ width: '100%', justifyContent: 'flex-start', marginBottom: '0.35rem', padding: '0.4rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => handleAfterClick(onOpenOnboarding)}
          >
            <span>🌱 {t.startOnboarding}</span>
          </button>
        )}

        {/* Farmer Account Sign-In / Logout */}
        {authUser ? (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0.35rem 0.5rem', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
            <button
              type="button"
              className="topbar-btn"
              style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '175px', justifyContent: 'flex-start', padding: '0.2rem 0.35rem' }}
              onClick={() => handleAfterClick(onOpenAuthModal)}
              title={t.accountGoogleLink}
            >
              👤 {authUser.name || authUser.email}
            </button>
            <button type="button" className="topbar-btn" onClick={onLogout} title={t.logoutLabel} aria-label={t.logoutLabel}>
              <LogOut size={13} />
            </button>
          </div>
        ) : (
          onOpenAuthModal && (
            <button type="button" className="new-chat-btn" style={{ marginBottom: '0.4rem' }} onClick={() => handleAfterClick(onOpenAuthModal)}>
              <div className="new-chat-left">
                <LogIn size={15} />
                <span>{t.signInRegister}</span>
              </div>
            </button>
          )
        )}

        {/* Language Switcher (मराठी / हिन्दी / English) */}
        <div className="lang-selector-full" role="group" aria-label="Language Switcher">
          <button
            type="button"
            className={`lang-tab ${lang === 'mr' ? 'active' : ''}`}
            onClick={() => onLangChange('mr')}
          >
            मराठी
          </button>
          <button
            type="button"
            className={`lang-tab ${lang === 'hi' ? 'active' : ''}`}
            onClick={() => onLangChange('hi')}
          >
            हिन्दी
          </button>
          <button
            type="button"
            className={`lang-tab ${lang === 'en' ? 'active' : ''}`}
            onClick={() => onLangChange('en')}
          >
            English
          </button>
        </div>

        {/* Network Status */}
        <div className="sidebar-status-row">
          <div className={`status-pill ${isOnline ? 'online' : 'offline'}`}>
            {isOnline ? <Wifi size={12} /> : <WifiOff size={12} />}
            <span>{isOnline ? t.onlineStatus : t.offlineStatus}</span>
          </div>
        </div>
      </div>
    </aside>
  );
}
