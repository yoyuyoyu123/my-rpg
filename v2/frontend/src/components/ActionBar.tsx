import React from 'react';

interface Props {
  value: string;
  mode: 'action' | 'intent';
  busy: boolean;
  dailyActions?: string[];
  onChange: (val: string) => void;
  onToggleMode: () => void;
  onSend: () => void;
  onQuickSend?: (text: string) => void;
}

export const ActionBar: React.FC<Props> = ({
  value,
  mode,
  busy,
  dailyActions = [],
  onChange,
  onToggleMode,
  onSend,
  onQuickSend,
}) => {
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!busy && value.trim()) onSend();
    }
  };

  return (
    <div className="action-bar">
      {onQuickSend && (
        <div className="quick-daily-bar">
          <button
            type="button"
            className="daily-chip time-skip"
            disabled={busy}
            onClick={() => onQuickSend('我决定直接快进，一觉睡到天亮进入第二天，看看有什么新变化')}
            title="触发热奈特省略模式，直接跨过等待时间"
          >
            ⏭ 跳到明天
          </button>
          {dailyActions.slice(0, 6).map((act) => (
            <button
              key={act}
              type="button"
              className="daily-chip"
              disabled={busy}
              onClick={() => onQuickSend(`我打算去${act}`)}
            >
              {act}
            </button>
          ))}
        </div>
      )}
      <div className="action-inner">
        <button
          type="button"
          className={`mode-btn ${mode === 'intent' ? 'intent' : ''}`}
          onClick={onToggleMode}
          title="切换：照实行动（受世界与背包约束） / 导演意念（微调走向或埋入奇遇）"
        >
          {mode === 'intent' ? '🔮 意念' : '⌨️ 行动'}
        </button>
        <textarea
          className="action-input"
          rows={1}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            mode === 'intent'
              ? '导演意念：微调剧情走向、埋入奇遇或纠偏（发送后自动切回行动）'
              : '你想做什么？（Enter 发送，Shift+Enter 换行）'
          }
        />
        <button type="button" className="btn primary" disabled={busy || !value.trim()} onClick={onSend}>
          {busy ? '推演中…' : '发送'}
        </button>
      </div>
    </div>
  );
};
