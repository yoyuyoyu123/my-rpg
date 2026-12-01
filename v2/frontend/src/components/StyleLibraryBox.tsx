import React, { useEffect, useState } from 'react';
import {
  bindSessionStyle,
  createCustomStyle,
  deleteCustomStyle,
  fetchStyleLibrary,
  type StyleExemplar,
} from '../api/client';

interface Props {
  sessionId: string;
  intent: Record<string, unknown>;
  onIntentUpdated: (intent: Record<string, unknown>) => void;
}

export const StyleLibraryBox: React.FC<Props> = ({ sessionId, intent, onIntentUpdated }) => {
  const [items, setItems] = useState<StyleExemplar[]>([]);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [sample, setSample] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  const pinnedId = String(intent.style_exemplar_id || '');
  const customActive = Boolean(String(intent.custom_style_sample || '').trim());

  useEffect(() => {
    fetchStyleLibrary()
      .then((res) => setItems(res.items || []))
      .catch(() => {});
  }, []);

  const handleSelect = async (id: string) => {
    setBusy(true);
    setMsg('');
    try {
      const res = await bindSessionStyle(sessionId, { style_exemplar_id: id, custom_style_sample: '' });
      onIntentUpdated(res.intent);
      setMsg(id ? '已锁定本局文风样文！下一回合立即生效' : '已切回智能按场景自动匹配');
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleSaveCustom = async () => {
    if (!name.trim() || sample.trim().length < 20) {
      setMsg('请填写名称，并粘贴至少 20 字的文风样文');
      return;
    }
    setBusy(true);
    setMsg('');
    try {
      const created = await createCustomStyle({ name: name.trim(), sample: sample.trim(), style: 'lightnovel' });
      setItems(created.items);
      const bound = await bindSessionStyle(sessionId, { style_exemplar_id: created.item.id, custom_style_sample: '' });
      onIntentUpdated(bound.intent);
      setName('');
      setSample('');
      setAdding(false);
      setMsg(`已保存「${created.item.name}」并应用到本局！`);
    } catch (e) {
      setMsg(String(e));
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setBusy(true);
    try {
      const res = await deleteCustomStyle(id);
      setItems(res.items);
      if (pinnedId === id) {
        const bound = await bindSessionStyle(sessionId, { style_exemplar_id: '' });
        onIntentUpdated(bound.intent);
      }
    } finally {
      setBusy(false);
    }
  };

  const selectedItem = items.find((x) => x.id === pinnedId);

  return (
    <div className="hud-box" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h4 style={{ margin: 0 }}>▸ 📚 文风芯片库 (Few-shot)</h4>
        <button type="button" className="edit-btn" onClick={() => setAdding((v) => !v)}>
          {adding ? '收起' : '+ 贴样文'}
        </button>
      </div>
      <div style={{ fontSize: 11, color: 'var(--dm)', lineHeight: 1.5 }}>
        写手 Agent 每回合只照着 1 段 200 字标杆样文的语感、句长与吐槽节奏来写，不再死背规则。
      </div>

      <label style={{ fontSize: 12, color: 'var(--dm)' }}>
        本局文风芯片：
        <select
          className="btn"
          style={{ width: '100%', marginTop: 4 }}
          disabled={busy}
          value={customActive ? '' : pinnedId}
          onChange={(e) => void handleSelect(e.target.value)}
        >
          <option value="">✨ 智能按场景自动匹配（推荐：穿越序章/日常/斗嘴/战斗自动切）</option>
          {items.map((it) => (
            <option key={it.id} value={it.id}>
              {it.builtin ? '📘' : '⭐'} {it.name}
            </option>
          ))}
        </select>
      </label>

      {selectedItem && (
        <details style={{ fontSize: 11, color: 'var(--dm)' }}>
          <summary style={{ cursor: 'pointer', color: 'var(--g)' }}>
            预览当前样文（{selectedItem.sample.length} 字）
            {!selectedItem.builtin && (
              <button
                type="button"
                className="edit-btn"
                style={{ marginLeft: 8 }}
                onClick={(e) => {
                  e.preventDefault();
                  void handleDelete(selectedItem.id);
                }}
              >
                删除
              </button>
            )}
          </summary>
          <div style={{ marginTop: 6, whiteSpace: 'pre-wrap', lineHeight: 1.6, background: 'rgba(0,0,0,0.16)', padding: 8, borderRadius: 6, color: 'var(--t)' }}>
            {selectedItem.sample}
          </div>
        </details>
      )}

      {adding && (
        <div className="mini-form" style={{ marginBottom: 0, paddingBottom: 0, borderBottom: 'none' }}>
          <input
            className="sz-input"
            placeholder="文风名称（如：美好世界沙雕流 / 骨王扮猪吃虎）"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <textarea
            className="sz-input"
            rows={5}
            placeholder="贴一段你最喜欢的 150–400 字轻小说/网文片段（只学它的语感、句长与对话节奏，绝不照搬剧情）…"
            value={sample}
            onChange={(e) => setSample(e.target.value)}
          />
          <button type="button" className="btn primary" disabled={busy} onClick={() => void handleSaveCustom()}>
            💾 保存到我的文风库并应用
          </button>
        </div>
      )}

      {msg && <div style={{ fontSize: 11, color: 'var(--ok)' }}>{msg}</div>}
    </div>
  );
};
