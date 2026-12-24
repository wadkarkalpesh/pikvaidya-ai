import React, { useState } from 'react';
import {
  Plus,
  PanelLeftClose,
  Sprout,
  MessageSquare,
  Trash2,
  Search,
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
  threads,
  activeSessionId,
  onSelectThread,
  onRenameThread,
  onDeleteThread,
  onNewChat,
  authUser,
  onOpenAuthModal,
  onOpenProfileModal,
  onLogout,
  onCloseMobile
}) {
  const [searchQuery, setSearchQuery] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [editTitle, setEditTitle] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const handleAfterClick = (fn) => {
    if (fn) fn();
    if (onCloseMobile) onCloseMobile();
  };

  const q = searchQuery.trim().toLowerCase();
  const filteredThreads = q
    ? threads.filter(
        (th) =>
          (th.title || '').toLowerCase().includes(q) ||
          (th.crop || '').toLowerCase().includes(q)
      )
    : threads;

  const renderThreadRow = (thread) => {
    const isActive = thread.session_id === activeSessionId;
    const isEditing = editingId === thread.session_id;
    const isConfirmingDelete = confirmDeleteId === thread.session_id;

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
        ) : isConfirmingDelete ? (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.35rem', width: '100%', padding: '0.3rem 0.45rem' }}>
            <span style={{ fontSize: '0.78rem', color: '#b91c1c', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {t.deleteChatConfirm || 'Delete chat?'}
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.2rem', flexShrink: 0 }}>
              <button
                type="button"
                className="thread-delete-btn"
                style={{ opacity: 1, color: '#dc2626' }}
                onClick={() => {
                  if (onDeleteThread) onDeleteThread(thread.session_id);
                  setConfirmDeleteId(null);
                }}
                title={t.deleteChat}
                aria-label={t.deleteChat}
              >
                <Check size={14} />
              </button>
              <button
                type="button"
                className="thread-pin-btn"
                style={{ opacity: 1 }}
                onClick={() => setConfirmDeleteId(null)}
                title={t.cancel}
                aria-label={t.cancel}
              >
                <X size={14} />
              </button>
            </div>
          </div>
        ) : (
          <>
            <button
              type="button"
              className="thread-select-btn"
              onClick={() => handleAfterClick(() => onSelectThread(thread.session_id))}
              title={thread.title}
            >
              <MessageSquare size={14} className="thread-icon" />
              <span className="thread-title-text">{thread.title}</span>
            </button>
            <div className="thread-row-actions">
              {onRenameThread && (
                <button
                  type="button"
                  className="thread-pin-btn"
                  onClick={(e) => {
                    e.stopPropagation();
                    setConfirmDeleteId(null);
                    setEditingId(thread.session_id);
                    setEditTitle(thread.title || '');
                  }}
                  title={t.renameChat || 'Rename'}
                  aria-label={t.renameChat || 'Rename'}
                >
                  <Pencil size={13} />
                </button>
              )}
              <button
                type="button"
                className="thread-delete-btn"
                onClick={(e) => {
                  e.stopPropagation();
                  setEditingId(null);
                  setConfirmDeleteId(thread.session_id);
                }}
                title={t.deleteChat}
                aria-label={t.deleteChat}
              >
                <Trash2 size={13} />
              </button>
            </div>
          </>
        )}
      </div>
    );
  };

  const userInitial = authUser?.name ? authUser.name.trim().charAt(0).toUpperCase() : 'U';

  return (
    <aside className={`claude-sidebar ${isOpen ? 'open' : 'collapsed'}`}>
      <div className="sidebar-top">
        <div className="sidebar-brand-row">
          <a
            href="#new"
            className="sidebar-brand"
            onClick={(e) => {
              e.preventDefault();
              handleAfterClick(onNewChat);
            }}
          >
            <div className="brand-mark">
              <Sprout size={18} />
            </div>
            <div className="brand-text">
              <span className="brand-name">{t.appTitle}</span>
            </div>
          </a>
          <button
            type="button"
            className="icon-btn sidebar-collapse-btn"
            onClick={onToggle}
            title="Toggle sidebar"
            aria-label="Toggle sidebar"
          >
            <PanelLeftClose size={18} />
          </button>
        </div>

        <button
          type="button"
          className="new-chat-btn"
          onClick={() => handleAfterClick(onNewChat)}
        >
          <Plus size={16} />
          <span>{t.newChat}</span>
        </button>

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
              <X size={12} />
            </button>
          )}
        </div>
      </div>

      <div className="sidebar-threads-section">
        <div className="threads-section-label">{t.recentChats}</div>
        {filteredThreads.length === 0 ? (
          <div className="threads-empty">
            {searchQuery ? t.noSearchResults : t.noConversations}
          </div>
        ) : (
          <div className="threads-list">
            {filteredThreads.map((th) => renderThreadRow(th))}
          </div>
        )}
      </div>

      <div className="sidebar-footer">
        {authUser ? (
          <div className="auth-user-row">
            <button
              type="button"
              className="auth-user-badge"
              onClick={() => handleAfterClick(onOpenProfileModal)}
              title={authUser.email || authUser.name}
            >
              <div className="memory-avatar">{userInitial}</div>
              <div className="memory-meta">
                <div className="memory-name">{authUser.name}</div>
                <div className="memory-sub">{authUser.email}</div>
              </div>
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={onLogout}
              title={t.logout || 'Sign Out'}
              aria-label={t.logout || 'Sign Out'}
            >
              <LogOut size={15} />
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="auth-signin-btn"
            onClick={() => handleAfterClick(onOpenAuthModal)}
          >
            <LogIn size={15} />
            <span>{t.signIn || 'Sign In / Register'}</span>
          </button>
        )}

        <div className="sidebar-lang-row" role="group" aria-label="Language">
          {[
            { code: 'mr', label: 'मराठी' },
            { code: 'hi', label: 'हिन्दी' },
            { code: 'en', label: 'English' }
          ].map((item) => (
            <button
              key={item.code}
              type="button"
              className={`lang-pill-btn ${lang === item.code ? 'active' : ''}`}
              onClick={() => onLangChange(item.code)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
}
