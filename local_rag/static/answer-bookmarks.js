const bookmarkElements = {
  feedback: document.querySelector('#answer-bookmarks-feedback'),
  list: document.querySelector('#answer-bookmarks-list'),
  search: document.querySelector('#answer-bookmarks-search'),
  topicFilter: document.querySelector('#answer-bookmarks-topic-filter'),
  refresh: document.querySelector('#answer-bookmarks-refresh'),
};

let bookmarkCollection = new URLSearchParams(window.location.search).get('collection')
  || localStorage.getItem('local-rag-current-collection') || 'default';
let bookmarkRequestVersion = 0;
let openedBookmarkId = null;

function bookmarkNode(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function bookmarkRequest(url, options = {}) {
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

function showBookmarkFeedback(message, kind = 'success') {
  bookmarkElements.feedback.textContent = message;
  bookmarkElements.feedback.dataset.kind = kind;
  bookmarkElements.feedback.hidden = !message;
}

function bookmarkSourceLink(source, collection) {
  const title = source.title || source.document || '未命名来源';
  const location = source.location ? ` · ${source.location}` : '';
  const link = bookmarkNode('a', 'answer-bookmark-source-link', `${title}${location}`);
  const sourceUrl = window.localRagSourceUrl
    ? window.localRagSourceUrl(source, collection)
    : source.url;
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

function updateBookmarkUrl(historyMode = 'replace') {
  const url = new URL(window.location.href);
  if (url.searchParams.get('view') !== 'answer-bookmarks') return;
  url.searchParams.set('collection', bookmarkCollection);
  const query = bookmarkElements.search.value.trim();
  const topic = bookmarkElements.topicFilter.value;
  if (query) url.searchParams.set('query', query);
  else url.searchParams.delete('query');
  if (topic) url.searchParams.set('topic', topic);
  else url.searchParams.delete('topic');
  if (openedBookmarkId) url.searchParams.set('bookmark', openedBookmarkId);
  else url.searchParams.delete('bookmark');
  window.history[historyMode === 'push' ? 'pushState' : 'replaceState'](null, '', url);
}

function bookmarkCard(bookmarkId) {
  return [...bookmarkElements.list.querySelectorAll('.answer-bookmark-card')]
    .find((card) => card.dataset.bookmarkId === String(bookmarkId));
}

function updateBookmarkTopics(topics) {
  const selectedTopic = bookmarkElements.topicFilter.value;
  const availableTopics = [...new Set(topics)].sort((a, b) => a.localeCompare(b, 'zh-CN'));
  bookmarkElements.topicFilter.replaceChildren(new Option('全部主题', ''));
  availableTopics.forEach((topic) => bookmarkElements.topicFilter.add(new Option(topic, topic)));
  if (availableTopics.includes(selectedTopic)) bookmarkElements.topicFilter.value = selectedTopic;
}

function renderBookmarkCard(bookmark, expanded = false) {
  const card = bookmarkNode('article', 'answer-bookmark-card');
  card.dataset.bookmarkId = String(bookmark.id);
  const heading = bookmarkNode('div', 'answer-bookmark-card-heading');
  const title = bookmarkNode('h3', '', bookmark.question);
  const topic = bookmarkNode('span', 'answer-bookmark-topic', bookmark.topic || '未分类');
  heading.append(title, topic);
  card.append(heading);

  const timestamp = bookmark.created_at;
  if (timestamp) {
    const date = new Date(timestamp);
    const label = Number.isNaN(date.getTime()) ? timestamp : date.toLocaleString('zh-CN', { dateStyle: 'medium', timeStyle: 'short' });
    card.append(bookmarkNode('p', 'answer-bookmark-meta', `知识库：${bookmark.collection || bookmarkCollection} · 收藏时间：${label}`));
  }

  const detail = bookmarkNode('div', 'answer-bookmark-detail');
  detail.hidden = !expanded;
  detail.append(bookmarkNode('p', 'answer-bookmark-answer', bookmark.answer));
  if (bookmark.note) detail.append(bookmarkNode('div', 'answer-bookmark-note', bookmark.note));
  if (bookmark.sources?.length) {
    const sourceSection = bookmarkNode('div', 'answer-bookmark-sources');
    sourceSection.append(bookmarkNode('h4', '', '原文引用'));
    const sourceList = bookmarkNode('ul', 'answer-bookmark-source-list');
    bookmark.sources.forEach((source) => {
      const item = bookmarkNode('li');
      item.append(bookmarkSourceLink(source, bookmark.collection || bookmarkCollection));
      if (source.excerpt) item.append(bookmarkNode('p', 'answer-bookmark-excerpt', source.excerpt));
      sourceList.append(item);
    });
    sourceSection.append(sourceList);
    detail.append(sourceSection);
  }
  if (expanded) {
    detail.append(createAnswerShareControls({
      question: bookmark.question,
      answer: bookmark.answer,
      collection: bookmark.collection || bookmarkCollection,
      mode: bookmark.mode || '',
      sources: bookmark.sources || [],
    }));
  }
  card.append(detail);

  const actions = bookmarkNode('div', 'answer-bookmark-actions');
  const openButton = bookmarkNode('button', 'button button-outline answer-bookmark-open-button', '打开回答');
  openButton.type = 'button';
  openButton.textContent = expanded ? '收起回答' : '打开回答';
  openButton.setAttribute('aria-expanded', String(expanded));
  openButton.addEventListener('click', async () => {
    const bookmarkId = String(bookmark.id);
    if (openedBookmarkId === bookmarkId && !detail.hidden) {
      openedBookmarkId = null;
      detail.hidden = true;
      openButton.textContent = '打开回答';
      openButton.setAttribute('aria-expanded', 'false');
      updateBookmarkUrl('push');
      return;
    }
    const previous = bookmarkCard(openedBookmarkId);
    if (previous) {
      const previousDetail = previous.querySelector('.answer-bookmark-detail');
      const previousButton = previous.querySelector('.answer-bookmark-open-button');
      if (previousDetail) previousDetail.hidden = true;
      if (previousButton) {
        previousButton.textContent = '打开回答';
        previousButton.setAttribute('aria-expanded', 'false');
      }
    }
    openedBookmarkId = bookmarkId;
    await loadBookmarkDetail(bookmarkId, 'push');
  });
  const editButton = bookmarkNode('button', 'text-button answer-bookmark-edit-button', '编辑');
  editButton.type = 'button';
  const exportButton = bookmarkNode('button', 'button button-outline answer-bookmark-export-button', '导出 Markdown');
  exportButton.type = 'button';
  const deleteButton = bookmarkNode('button', 'text-button answer-bookmark-delete-button', '删除');
  deleteButton.type = 'button';
  actions.append(openButton, editButton, exportButton, deleteButton);

  const editor = bookmarkNode('form', 'answer-bookmark-editor');
  editor.hidden = true;
  const topicLabel = bookmarkNode('label', '', '主题');
  const topicInput = bookmarkNode('input', 'answer-bookmark-topic-input');
  topicInput.type = 'text';
  topicInput.maxLength = 200;
  topicInput.value = bookmark.topic || '';
  topicLabel.append(topicInput);
  const noteLabel = bookmarkNode('label', '', '个人笔记');
  const noteInput = bookmarkNode('textarea', 'answer-bookmark-note-input');
  noteInput.rows = 3;
  noteInput.maxLength = 10000;
  noteInput.value = bookmark.note || '';
  noteLabel.append(noteInput);
  const saveButton = bookmarkNode('button', 'button button-green answer-bookmark-update-button', '保存修改');
  saveButton.type = 'submit';
  editor.append(topicLabel, noteLabel, saveButton);
  editor.addEventListener('submit', async (event) => {
    event.preventDefault();
    saveButton.disabled = true;
    try {
      await bookmarkRequest(`/api/answer-bookmarks/${bookmark.id}?collection=${encodeURIComponent(bookmarkCollection)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicInput.value, note: noteInput.value }),
      });
      showBookmarkFeedback('笔记已更新');
      await refreshBookmarks();
    } catch (error) {
      showBookmarkFeedback(error.message, 'error');
    } finally {
      saveButton.disabled = false;
    }
  });
  editButton.addEventListener('click', () => {
    editor.hidden = !editor.hidden;
    editButton.textContent = editor.hidden ? '编辑' : '收起编辑';
  });
  exportButton.addEventListener('click', async () => {
    exportButton.disabled = true;
    try {
      const response = await fetch(`/api/answer-bookmarks/${bookmark.id}/export?collection=${encodeURIComponent(bookmarkCollection)}`);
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
      showBookmarkFeedback('已导出 Markdown 笔记');
    } catch (error) {
      showBookmarkFeedback(error.message, 'error');
    } finally {
      exportButton.disabled = false;
    }
  });
  deleteButton.addEventListener('click', async () => {
    deleteButton.disabled = true;
    try {
      await bookmarkRequest(`/api/answer-bookmarks/${bookmark.id}?collection=${encodeURIComponent(bookmarkCollection)}`, { method: 'DELETE' });
      showBookmarkFeedback('笔记已删除');
      if (openedBookmarkId === String(bookmark.id)) {
        openedBookmarkId = null;
        updateBookmarkUrl();
      }
      await refreshBookmarks();
    } catch (error) {
      showBookmarkFeedback(error.message, 'error');
    } finally {
      deleteButton.disabled = false;
    }
  });
  card.append(actions, editor);
  return card;
}

async function loadBookmarkDetail(bookmarkId, historyMode = 'replace') {
  const collection = bookmarkCollection;
  const requestVersion = bookmarkRequestVersion;
  try {
    const payload = await bookmarkRequest(
      `/api/answer-bookmarks/${encodeURIComponent(bookmarkId)}?collection=${encodeURIComponent(collection)}`,
    );
    if (requestVersion !== bookmarkRequestVersion || collection !== bookmarkCollection || openedBookmarkId !== String(bookmarkId)) return;
    const card = renderBookmarkCard(payload.bookmark, true);
    const existing = bookmarkCard(bookmarkId);
    if (existing) existing.replaceWith(card);
    else bookmarkElements.list.append(card);
    updateBookmarkUrl(historyMode);
    if (historyMode === 'push') card.scrollIntoView({ block: 'nearest' });
  } catch (error) {
    if (requestVersion !== bookmarkRequestVersion || collection !== bookmarkCollection || openedBookmarkId !== String(bookmarkId)) return;
    if (error.status === 404 || error.message.includes('不存在') || error.message.includes('找不到此问答笔记')) {
      bookmarkCard(bookmarkId)?.remove();
      openedBookmarkId = null;
      updateBookmarkUrl();
      showBookmarkFeedback('这条问答笔记已不存在。', 'error');
    } else {
      showBookmarkFeedback(error.message, 'error');
    }
  }
}

async function refreshBookmarks() {
  const requestVersion = ++bookmarkRequestVersion;
  const topic = bookmarkElements.topicFilter.value;
  const params = new URLSearchParams({ collection: bookmarkCollection });
  const query = bookmarkElements.search?.value.trim() || '';
  if (query) params.set('query', query);
  if (topic) params.set('topic', topic);
  bookmarkElements.list.replaceChildren(bookmarkNode('p', 'faq-muted', '正在加载问答笔记…'));
  try {
    const payload = await bookmarkRequest(`/api/answer-bookmarks?${params}`);
    if (requestVersion !== bookmarkRequestVersion) return;
    const topics = payload.topics || [];
    updateBookmarkTopics(topics);
    if (topic && !topics.includes(topic)) {
      bookmarkElements.topicFilter.value = '';
      updateBookmarkUrl();
      return refreshBookmarks();
    }
    const bookmarks = payload.bookmarks || [];
    if (!bookmarks.length) {
      bookmarkElements.list.replaceChildren(bookmarkNode('div', 'faq-empty-state'));
      const empty = bookmarkElements.list.firstElementChild;
      empty.append(bookmarkNode(
        'strong',
        '',
        query ? '没有找到匹配的问答笔记' : topic ? '此主题下还没有笔记' : '还没有收藏的问答',
      ));
      empty.append(bookmarkNode(
        'span',
        '',
        query ? '试试其他关键词，或清空搜索框。' : '在问答结果中选择“收藏为笔记”。',
      ));
    } else {
      bookmarkElements.list.replaceChildren(...bookmarks.map((bookmark) => renderBookmarkCard(bookmark)));
    }
    if (openedBookmarkId) await loadBookmarkDetail(openedBookmarkId);
  } catch (error) {
    if (requestVersion === bookmarkRequestVersion) bookmarkElements.list.replaceChildren(bookmarkNode('p', 'answer-bookmarks-error', error.message));
  }
}

window.addEventListener('answerbookmarkadd', async (event) => {
  const { question, answer, mode, sources, collection, button, feedback } = event.detail;
  if (!sources?.length || button.disabled) return;
  button.disabled = true;
  const idleLabel = button.textContent;
  feedback.textContent = '正在保存笔记…';
  let saved = false;
  try {
    const payload = await bookmarkRequest('/api/answer-bookmarks', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, answer, mode, sources, collection, topic: '', note: '' }),
    });
    saved = true;
    button.textContent = '已收藏为笔记';
    feedback.replaceChildren(document.createTextNode('已收藏为笔记 '));
    const viewButton = bookmarkNode('button', 'text-button answer-bookmark-view-button', '查看笔记');
    viewButton.type = 'button';
    viewButton.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('answerbookmarkview', {
        detail: { collection, bookmarkId: payload.bookmark.id },
      }));
    });
    feedback.append(viewButton);
    if (collection === bookmarkCollection) await refreshBookmarks();
    return payload.bookmark;
  } catch (error) {
    button.textContent = idleLabel;
    feedback.textContent = error.message;
    feedback.dataset.kind = 'error';
  } finally {
    if (!saved) button.disabled = false;
  }
});

bookmarkElements.topicFilter.addEventListener('change', () => {
  openedBookmarkId = null;
  updateBookmarkUrl();
  refreshBookmarks();
});
bookmarkElements.search?.addEventListener('input', () => {
  openedBookmarkId = null;
  updateBookmarkUrl();
  window.clearTimeout(bookmarkElements.search._refreshTimer);
  bookmarkElements.search._refreshTimer = window.setTimeout(refreshBookmarks, 220);
});
bookmarkElements.refresh?.addEventListener('click', refreshBookmarks);
window.addEventListener('answerbookmarksopen', (event) => {
  const params = new URLSearchParams(window.location.search);
  const bookmarkId = event.detail?.bookmarkId ?? params.get('bookmark');
  bookmarkElements.search.value = event.detail?.bookmarkId
    ? ''
    : (params.get('query') || '');
  const topic = event.detail?.bookmarkId ? '' : (params.get('topic') || '');
  const hasTopic = [...bookmarkElements.topicFilter.options].some((option) => option.value === topic);
  if (topic && !hasTopic) bookmarkElements.topicFilter.add(new Option(topic, topic));
  bookmarkElements.topicFilter.value = topic;
  openedBookmarkId = bookmarkId ? String(bookmarkId) : null;
  refreshBookmarks();
});
window.addEventListener('collectionchange', (event) => {
  const collection = event.detail?.collection || bookmarkCollection;
  if (collection !== bookmarkCollection) {
    bookmarkCollection = collection;
    if (!event.detail?.restore) {
      bookmarkElements.search.value = '';
      bookmarkElements.topicFilter.value = '';
      openedBookmarkId = null;
      updateBookmarkUrl();
    }
  }
  showBookmarkFeedback('');
  refreshBookmarks();
});
