import React, { useMemo, useState } from 'react';
import {
  Plus,
  PanelLeftClose,
  Sprout,
  MessageSquare,
  Trash2,
  Search,
  Bookmark,
  X,
  LogIn,
  LogOut,
  Pencil,
  Check,
  Settings,
  HelpCircle
} from 'lucide-react';

function getDateBucket(dateStr) {
  if (!dateStr) return 'older';
  const d = new Date(dateStr);
  if (Number.isNaN(d.getTime())) return 'older';
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startOfMsg = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startOfToday - startOfMsg) / 86400000);
  if (diffDays <= 0) return 'today';
  if (diffDays === 1) return 'yesterday';
  if (diffDays <= 7) return 'previous7Days';
  return 'older';
}

export default function Sidebar({
  isOpen,
  onToggle,
  lang,
  onLangChange,
  t,
  threads,
  activeSessionId,
  pinnedIds = [],
  onTogglePinThread,
  onSelectThread,
  onRenameThread,
  onDeleteThread,
  onNewChat,
  authUser,
  onOpenAuthModal,
  onOpenProfileModal,
  onOpenHelpModal,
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
  const filteredThreads = useMemo(
    () =>
      q
        ? threads.filter(
            (th) =>
              (th.title || '').toLowerCase().includes(q) ||
              (th.crop || '').toLowerCase().includes(q)
          )
        : threads,
    [threads, q]
  );

  const pinnedSet = new Set(pinnedIds || []);
  const pinnedThreads = filteredThreads.filter((th) => pinnedSet.has(th.session_id));
  const unpinnedThreads = filteredThreads.filter((th) => !pinnedSet.has(th.session_id));

  const groupedRecent = useMemo(() => {
    const groups = { today: [], yesterday: [], previous7Days: [], older: [] };
    for (const th of unpinnedThreads) {
      const bucket = getDateBucket(th.updated_at || th.created_at);
      groups[bucket].push(th);
    }
    return groups;
  }, [unpinnedThreads]);

  const renderThreadRow = (thread, isPinned) => {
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
                  <Bookmark size={13} fill={isPinned ? 'currentColor' : 'none'} />
                </button>
              )}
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
        {pinnedThreads.length > 0 && (
          <div style={{ marginBottom: '0.65rem' }}>
            <div className="threads-section-label">{t.savedChats}</div>
            <div className="threads-list">
              {pinnedThreads.map((th) => renderThreadRow(th, true))}
            </div>
          </div>
        )}

        {filteredThreads.length === 0 ? (
          <div className="threads-empty">
            {searchQuery ? t.noSearchResults : t.noConversations}
          </div>
        ) : (
          <>
            {[
              { key: 'today', label: t.today || 'Today' },
              { key: 'yesterday', label: t.yesterday || 'Yesterday' },
              { key: 'previous7Days', label: t.previous7Days || 'Previous 7 Days' },
              { key: 'older', label: t.older || 'Older' }
            ].map((grp) =>
              groupedRecent[grp.key].length > 0 ? (
                <div key={grp.key} style={{ marginBottom: '0.65rem' }}>
                  <div className="threads-section-label">{grp.label}</div>
                  <div className="threads-list">
                    {groupedRecent[grp.key].map((th) => renderThreadRow(th, false))}
                  </div>
                </div>
              ) : null
            )}
          </>
        )}
      </div>

      <div className="sidebar-footer">
        {authUser ? (
          <div className="auth-user-row">
            <button
              type="button"
              className="auth-user-badge"
              onClick={() => handleAfterClick(() => onOpenProfileModal('account'))}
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

        <div style={{ display: 'flex', gap: '0.35rem', marginTop: '0.15rem' }}>
          <button
            type="button"
            className="secondary-btn"
            style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.35rem', padding: '0.38rem 0.5rem', fontSize: '0.78rem' }}
            onClick={() => handleAfterClick(() => onOpenProfileModal('preferences'))}
          >
            <Settings size={13} />
            <span>{lang === 'mr' ? 'सेटिंग्ज' : lang === 'hi' ? 'सेटिंग्स' : 'Settings'}</span>
          </button>
          <button
            type="button"
            className="secondary-btn"
            style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.35rem', padding: '0.38rem 0.5rem', fontSize: '0.78rem' }}
            onClick={() => handleAfterClick(onOpenHelpModal)}
          >
            <HelpCircle size={13} />
            <span>{lang === 'mr' ? 'मदत' : lang === 'hi' ? 'मदद' : 'Help'}</span>
          </button>
        </div>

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
