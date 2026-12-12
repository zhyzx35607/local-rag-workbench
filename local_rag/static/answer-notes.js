const noteElements = {
  feedback: document.querySelector('#answer-notes-feedback'),
  list: document.querySelector('#answer-notes-list'),
  search: document.querySelector('#answer-notes-search'),
  refresh: document.querySelector('#answer-notes-refresh'),
};

let noteCollection = new URLSearchParams(window.location.search).get('collection')
  || localStorage.getItem('local-rag-current-collection') || 'default';
let noteRequestVersion = 0;
let openedNoteId = null;
let editingNoteId = null;
let editingNoteDraft = null;

function noteNode(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function noteRequest(url, options = {}) {
  return fetch(url, options).then(async (response) => {
    if (!response.ok) {
      const payload = await response.json();
      const error = new Error(payload.detail || `请求失败（${response.status}）`);
      error.status = response.status;
      throw error;
    }
    return response.status === 204 ? {} : response.json();
  });
}

function showNoteFeedback(message, kind = 'success') {
  noteElements.feedback.textContent = message;
  noteElements.feedback.dataset.kind = kind;
  noteElements.feedback.hidden = !message;
}

function noteSourceLink(source, collection) {
  const title = source.title || source.document || '未命名来源';
  const citation = source.citation_index ? `[${source.citation_index}] ` : '';
  const location = source.location ? ` · ${source.location}` : '';
  const link = noteNode('a', 'answer-note-source-link answer-bookmark-source-link', `${citation}${title}${location}`);
  const sourceUrl = source.url || (window.localRagSourceUrl
    ? window.localRagSourceUrl(source, collection)
    : null);
  if (!sourceUrl || (source.id == null && !source.url)) {
    link.setAttribute('aria-disabled', 'true');
    return link;
  }
  const url = new URL(sourceUrl, window.location.origin);
  if (url.origin === window.location.origin && (url.pathname.startsWith('/source/') || url.pathname.startsWith('/audio/'))) {
    url.searchParams.set('collection', collection);
  }
  link.href = url.origin === window.location.origin
    ? `${url.pathname}${url.search}${url.hash}`
    : url.href;
  link.target = '_blank';
  link.rel = 'noopener';
  return link;
}

function updateNoteUrl(historyMode = 'replace') {
  const url = new URL(window.location.href);
  if (url.searchParams.get('view') !== 'answer-notes') return;
  url.searchParams.set('collection', noteCollection);
  const query = noteElements.search.value.trim();
  if (query) url.searchParams.set('query', query);
  else url.searchParams.delete('query');
  url.searchParams.delete('topic');
  if (openedNoteId) url.searchParams.set('note', openedNoteId);
  else url.searchParams.delete('note');
  window.history[historyMode === 'push' ? 'pushState' : 'replaceState'](null, '', url);
}

function noteCard(noteId) {
  return [...noteElements.list.querySelectorAll('.answer-note-card')]
    .find((card) => card.dataset.noteId === String(noteId));
}

function renderNoteCard(note, expanded = false, editing = false) {
  const card = noteNode('article', 'answer-note-card answer-bookmark-card');
  card.dataset.noteId = String(note.id);
  const heading = noteNode('div', 'answer-note-card-heading answer-bookmark-card-heading');
  heading.append(noteNode('h3', '', note.title || note.question || '未命名笔记'));
  card.append(heading);

  const timestamp = note.updated_at || note.created_at;
  if (timestamp) {
    const date = new Date(timestamp);
    const label = Number.isNaN(date.getTime()) ? timestamp : date.toLocaleString('zh-CN', { dateStyle: 'medium', timeStyle: 'short' });
    card.append(noteNode('p', 'answer-note-meta answer-bookmark-meta', `知识库：${note.collection || noteCollection} · 更新于：${label}`));
  }

  const detail = noteNode('div', 'answer-note-detail answer-bookmark-detail');
  detail.hidden = !expanded;
  detail.append(noteNode('p', 'answer-note-question answer-bookmark-question', `问题：${note.question}`));
  detail.append(noteNode('p', 'answer-note-answer answer-bookmark-answer', note.answer));
  if (note.sources?.length) {
    const sourceSection = noteNode('div', 'answer-note-sources answer-bookmark-sources');
    sourceSection.append(noteNode('h4', '', '所选引用与原文来源'));
    const sourceList = noteNode('ul', 'answer-note-source-list answer-bookmark-source-list');
    note.sources.forEach((source) => {
      const item = noteNode('li');
      item.append(noteSourceLink(source, note.collection || noteCollection));
      const excerpt = source.selected_excerpt || source.excerpt || source.content;
      if (excerpt) item.append(noteNode('p', 'answer-note-excerpt answer-bookmark-excerpt', excerpt));
      sourceList.append(item);
    });
    sourceSection.append(sourceList);
    detail.append(sourceSection);
  }
  if (expanded) {
    detail.append(createAnswerShareControls({
      question: note.question,
      answer: note.answer,
      collection: note.collection || noteCollection,
      mode: note.mode || '',
      sources: note.sources || [],
    }));
  }
  card.append(detail);

  const actions = noteNode('div', 'answer-note-actions answer-bookmark-actions');
  const openButton = noteNode('button', 'button button-outline answer-note-open-button answer-bookmark-open-button', expanded ? '收起回答' : '打开回答');
  openButton.type = 'button';
  openButton.setAttribute('aria-expanded', String(expanded));
  openButton.addEventListener('click', async () => {
    const noteId = String(note.id);
    if (openedNoteId === noteId && !detail.hidden) {
      openedNoteId = null;
      detail.hidden = true;
      openButton.textContent = '打开回答';
      openButton.setAttribute('aria-expanded', 'false');
      updateNoteUrl('push');
      return;
    }
    const previous = noteCard(openedNoteId);
    if (previous) {
      const previousDetail = previous.querySelector('.answer-note-detail');
      const previousButton = previous.querySelector('.answer-note-open-button');
      if (previousDetail) previousDetail.hidden = true;
      if (previousButton) {
        previousButton.textContent = '打开回答';
        previousButton.setAttribute('aria-expanded', 'false');
      }
    }
    openedNoteId = noteId;
    await loadNoteDetail(noteId, 'push');
  });
  const editButton = noteNode(
    'button',
    'text-button answer-note-edit-button answer-bookmark-edit-button',
    editing ? '收起编辑' : '编辑标题',
  );
  editButton.type = 'button';
  const exportButton = noteNode('button', 'button button-outline answer-note-export-button answer-bookmark-export-button', '导出 Markdown');
  exportButton.type = 'button';
  const deleteButton = noteNode('button', 'text-button answer-note-delete-button answer-bookmark-delete-button', '删除');
  deleteButton.type = 'button';
  actions.append(openButton, editButton, exportButton, deleteButton);

  const editor = noteNode('form', 'answer-note-editor answer-bookmark-editor');
  editor.hidden = !editing;
  const titleLabel = noteNode('label', '', '笔记标题');
  const titleInput = noteNode('input', 'answer-note-title-input answer-bookmark-title-input');
  titleInput.type = 'text';
  titleInput.maxLength = 200;
  titleInput.required = true;
  titleInput.value = editing && editingNoteDraft !== null
    ? editingNoteDraft
    : (note.title || note.question || '');
  titleInput.addEventListener('input', () => {
    if (editingNoteId === String(note.id)) editingNoteDraft = titleInput.value;
  });
  titleLabel.append(titleInput);
  const saveButton = noteNode('button', 'button button-green answer-note-title-save-button answer-bookmark-title-save-button', '保存标题');
  saveButton.type = 'submit';
  editor.append(titleLabel, saveButton);
  editor.addEventListener('submit', async (event) => {
    event.preventDefault();
    saveButton.disabled = true;
    editingNoteDraft = titleInput.value;
    try {
      await noteRequest(`/api/answer-notes/${note.id}?collection=${encodeURIComponent(noteCollection)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: titleInput.value }),
      });
      showNoteFeedback('笔记标题已更新');
      editingNoteId = null;
      editingNoteDraft = null;
      await refreshNotes();
    } catch (error) {
      showNoteFeedback(error.message, 'error');
    } finally {
      saveButton.disabled = false;
    }
  });
  editButton.addEventListener('click', () => {
    if (editingNoteId === String(note.id)) {
      editingNoteId = null;
      editingNoteDraft = null;
    } else {
      editingNoteId = String(note.id);
      editingNoteDraft = titleInput.value;
    }
    editor.hidden = editingNoteId !== String(note.id);
    editButton.textContent = editor.hidden ? '编辑标题' : '收起编辑';
    if (!editor.hidden) titleInput.focus({ preventScroll: true });
  });
  exportButton.addEventListener('click', async () => {
    exportButton.disabled = true;
    try {
      const response = await fetch(`/api/answer-notes/${note.id}/export?collection=${encodeURIComponent(noteCollection)}`);
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(payload.detail || `导出失败（${response.status}）`);
      }
      const blob = await response.blob();
      const disposition = response.headers.get('Content-Disposition') || '';
      const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || '知识笔记.md';
      const downloadUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = filename;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
      showNoteFeedback('已导出 Markdown 笔记');
    } catch (error) {
      showNoteFeedback(error.message, 'error');
    } finally {
      exportButton.disabled = false;
    }
  });
  deleteButton.addEventListener('click', async () => {
    deleteButton.disabled = true;
    try {
      await noteRequest(`/api/answer-notes/${note.id}?collection=${encodeURIComponent(noteCollection)}`, { method: 'DELETE' });
      showNoteFeedback('笔记已删除');
      if (openedNoteId === String(note.id)) {
        openedNoteId = null;
        updateNoteUrl();
      }
      await refreshNotes();
    } catch (error) {
      showNoteFeedback(error.message, 'error');
    } finally {
      deleteButton.disabled = false;
    }
  });
  card.append(actions, editor);
  return card;
}

async function loadNoteDetail(noteId, historyMode = 'replace') {
  const collection = noteCollection;
  const requestVersion = noteRequestVersion;
  try {
    const payload = await noteRequest(
      `/api/answer-notes/${encodeURIComponent(noteId)}?collection=${encodeURIComponent(collection)}`,
    );
    if (requestVersion !== noteRequestVersion || collection !== noteCollection || openedNoteId !== String(noteId)) return;
    const card = renderNoteCard(payload.note, true, editingNoteId === String(noteId));
    const existing = noteCard(noteId);
    if (existing) existing.replaceWith(card);
    else noteElements.list.append(card);
    updateNoteUrl(historyMode);
    if (historyMode === 'push') card.scrollIntoView({ block: 'nearest' });
  } catch (error) {
    if (requestVersion !== noteRequestVersion || collection !== noteCollection || openedNoteId !== String(noteId)) return;
    if (error.status === 404) {
      noteCard(noteId)?.remove();
      openedNoteId = null;
      updateNoteUrl();
      showNoteFeedback('这条问答笔记已不存在。', 'error');
    } else {
      showNoteFeedback(error.message, 'error');
    }
  }
}

async function refreshNotes() {
  const requestVersion = ++noteRequestVersion;
  const params = new URLSearchParams({ collection: noteCollection });
  const query = noteElements.search?.value.trim() || '';
  if (query) params.set('query', query);
  if (!noteElements.list.hasChildNodes()) {
    noteElements.list.replaceChildren(noteNode('p', 'faq-muted', '正在加载问答笔记…'));
  }
  try {
    const payload = await noteRequest(`/api/answer-notes?${params}`);
    if (requestVersion !== noteRequestVersion) return;
    const notes = payload.notes || [];
    if (!notes.length) {
      noteElements.list.replaceChildren(noteNode('div', 'faq-empty-state'));
      const empty = noteElements.list.firstElementChild;
      empty.append(noteNode('strong', '', query ? '没有找到匹配的问答笔记' : '还没有问答笔记'));
      empty.append(noteNode('span', '', query ? '试试其他关键词，或清空搜索框。' : '在问答结果中选择“保存引用笔记”。'));
    } else {
      noteElements.list.replaceChildren(...notes.map((note) => (
        renderNoteCard(
          note,
          String(note.id) === openedNoteId,
          String(note.id) === editingNoteId,
        )
      )));
    }
    if (openedNoteId && !notes.some((note) => String(note.id) === openedNoteId)) {
      await loadNoteDetail(openedNoteId);
    }
  } catch (error) {
    if (requestVersion === noteRequestVersion) noteElements.list.replaceChildren(noteNode('p', 'answer-notes-error', error.message));
  }
}

window.addEventListener('answernoteadd', async (event) => {
  const { question, answer, mode, sources, collection, title, button, feedback } = event.detail;
  if (!sources?.length || button.disabled) return;
  button.disabled = true;
  button.dataset.saveState = 'saving';
  const idleLabel = button.textContent;
  button.textContent = '正在保存…';
  feedback.textContent = '正在保存笔记…';
  delete feedback.dataset.kind;
  let saved = false;
  try {
    const payload = await noteRequest('/api/answer-notes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, answer, mode, sources, collection, title }),
    });
    saved = true;
    button.dataset.saveState = 'saved';
    button.textContent = '已保存笔记';
    button.form.querySelectorAll('input, textarea').forEach((input) => { input.disabled = true; });
    feedback.replaceChildren(document.createTextNode('已保存引用笔记 '));
    const viewButton = noteNode('button', 'text-button answer-note-view-button answer-bookmark-view-button', '查看笔记');
    viewButton.type = 'button';
    viewButton.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('answernoteopen', {
        detail: { collection, noteId: payload.note.id },
      }));
    });
    feedback.append(viewButton);
    if (collection === noteCollection) await refreshNotes();
    return payload.note;
  } catch (error) {
    button.textContent = idleLabel;
    button.disabled = false;
    feedback.textContent = error.message;
    feedback.dataset.kind = 'error';
  } finally {
    if (!saved) {
      delete button.dataset.saveState;
      button.disabled = false;
    }
  }
});

noteElements.search?.addEventListener('input', () => {
  openedNoteId = null;
  editingNoteId = null;
  editingNoteDraft = null;
  updateNoteUrl();
  window.clearTimeout(noteElements.search._refreshTimer);
  noteElements.search._refreshTimer = window.setTimeout(refreshNotes, 220);
});
noteElements.refresh?.addEventListener('click', refreshNotes);
window.addEventListener('answernotesopen', (event) => {
  const params = new URLSearchParams(window.location.search);
  const noteId = event.detail?.noteId ?? params.get('note');
  noteElements.search.value = event.detail?.noteId ? '' : (params.get('query') || '');
  openedNoteId = noteId ? String(noteId) : null;
  refreshNotes();
});
window.addEventListener('collectionchange', (event) => {
  const collection = event.detail?.collection || noteCollection;
  if (collection !== noteCollection) {
    noteCollection = collection;
    if (!event.detail?.restore) {
      noteElements.search.value = '';
      openedNoteId = null;
      updateNoteUrl();
    }
  }
  showNoteFeedback('');
  refreshNotes();
});
