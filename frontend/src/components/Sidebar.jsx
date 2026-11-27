import React from 'react';
import {
  Plus,
  PanelLeftClose,
  Sprout,
  MessageSquare,
  Trash2,
  Wifi,
  WifiOff,
  SlidersHorizontal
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
  onSelectThread,
  onDeleteThread,
  onNewChat,
  memory,
  onOpenMemoryModal,
  onCloseMobile
}) {
  const handleAfterClick = (fn) => {
    if (fn) fn();
    if (onCloseMobile) onCloseMobile();
  };

  const cropLabel =
    memory?.primary_crop && memory.primary_crop !== 'auto'
      ? t[memory.primary_crop] || memory.primary_crop
      : t.autoDetect;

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

      {/* Conversation History List */}
      <div className="sidebar-body">
        <div className="sidebar-threads-section">
          <div className="sidebar-section-title">{t.recentChats}</div>

          <div className="history-group">
            {threads.map((thread) => {
              const isActive = thread.session_id === activeSessionId;
              return (
                <div
                  key={thread.session_id}
                  className={`thread-row ${isActive ? 'active' : ''}`}
                >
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
                </div>
              );
            })}

            {threads.length === 0 && (
              <div className="sidebar-empty-note">{t.noChatsYet}</div>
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
