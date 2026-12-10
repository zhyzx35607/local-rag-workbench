(() => {
  const elements = {
    answerArea: document.querySelector('#answer-area'),
    collection: document.querySelector('#collection-select'),
    exportButton: document.querySelector('#answer-bookmarks-export'),
    feedback: document.querySelector('#answer-bookmarks-feedback'),
    list: document.querySelector('#answer-bookmarks-list'),
    refreshButton: document.querySelector('#answer-bookmarks-refresh'),
    topicFilter: document.querySelector('#answer-bookmarks-topic-filter'),
  };

  let bookmarks = [];
  let selectedIds = new Set();
  let activeCollection = new URLSearchParams(window.location.search).get('collection')
    || localStorage.getItem('local-rag-current-collection')
    || 'default';
  let loadVersion = 0;

  function collectionQuery(collection = activeCollection) {
    return `?collection=${encodeURIComponent(collection)}`;
  }

  async function request(path, options = {}) {
    const response = await fetch(path, options);
    if (!response.ok) {
      let message = `请求失败（${response.status}）`;
      try {
        const payload = await response.json();
        message = payload.detail || message;
      } catch {
        // Keep the status message when the response is not JSON.
      }
      throw new Error(message);
    }
    return response;
  }

  function showFeedback(message, kind = 'success') {
    elements.feedback.textContent = message;
    if (message) elements.feedback.dataset.kind = kind;
    else delete elements.feedback.dataset.kind;
    elements.feedback.hidden = !message;
  }

  function selectedBookmarks() {
    return bookmarks.filter((bookmark) => selectedIds.has(bookmark.id));
  }

  function updateExportButton() {
    const count = selectedIds.size;
    elements.exportButton.disabled = count === 0;
    elements.exportButton.textContent = count
      ? `导出所选 Markdown（${count}）`
      : '导出所选 Markdown';
  }

  function refreshTopicFilter() {
    const currentTopic = elements.topicFilter.value;
    const topics = [...new Set(bookmarks.map((bookmark) => bookmark.topic || '未分类'))].sort((a, b) => a.localeCompare(b, 'zh-CN'));
    elements.topicFilter.replaceChildren(new Option('全部主题', ''));
    topics.forEach((topic) => elements.topicFilter.add(new Option(topic, topic)));
    elements.topicFilter.value = topics.includes(currentTopic) ? currentTopic : '';
  }

  function appendSources(container, bookmark) {
    const sources = Array.isArray(bookmark.sources) ? bookmark.sources : [];
    if (!sources.length) {
      const empty = document.createElement('p');
      empty.className = 'answer-bookmark-muted';
      empty.textContent = '此回答没有引用来源。';
      container.append(empty);
      return;
    }

    const heading = document.createElement('h4');
    heading.textContent = '引用来源';
    container.append(heading);
    const list = document.createElement('ul');
    list.className = 'answer-bookmark-sources';
    sources.forEach((source) => {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = window.localRagSourceUrl(source, bookmark.collection || activeCollection);
      link.target = '_blank';
      link.rel = 'noreferrer';
      link.textContent = `回看原文：${source.title || source.file || '来源资料'}${source.location ? ` · ${source.location}` : ''}`;
      item.append(link);
      if (source.excerpt) {
        const excerpt = document.createElement('p');
        excerpt.textContent = source.excerpt;
        item.append(excerpt);
      }
      list.append(item);
    });
    container.append(list);
  }

  function renderBookmark(bookmark) {
    const article = document.createElement('article');
    article.className = 'answer-bookmark-card';

    const heading = document.createElement('div');
    heading.className = 'answer-bookmark-card-heading';
    const selectLabel = document.createElement('label');
    selectLabel.className = 'answer-bookmark-select';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = selectedIds.has(bookmark.id);
    checkbox.setAttribute('aria-label', `选择导出：${bookmark.question || '未命名问题'}`);
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) selectedIds.add(bookmark.id);
      else selectedIds.delete(bookmark.id);
      updateExportButton();
    });
    selectLabel.append(checkbox);
    const question = document.createElement('h3');
    question.textContent = bookmark.question || '未命名问题';
    heading.append(selectLabel, question);
    article.append(heading);

    const answer = document.createElement('p');
    answer.className = 'answer-bookmark-answer';
    answer.textContent = bookmark.answer || '';
    article.append(answer);

    const sourceSection = document.createElement('div');
    sourceSection.className = 'answer-bookmark-source-section';
    appendSources(sourceSection, bookmark);
    article.append(sourceSection);

    const editForm = document.createElement('form');
    editForm.className = 'answer-bookmark-edit-form';
    const topicLabel = document.createElement('label');
    topicLabel.textContent = '主题';
    const topicInput = document.createElement('input');
    topicInput.type = 'text';
    topicInput.maxLength = 500;
    topicInput.value = bookmark.topic || '未分类';
    topicInput.required = true;
    topicLabel.append(topicInput);
    const noteLabel = document.createElement('label');
    noteLabel.textContent = '个人笔记';
    const noteInput = document.createElement('textarea');
    noteInput.rows = 3;
    noteInput.value = bookmark.note || '';
    noteInput.placeholder = '补充要点或复习提示';
    noteLabel.append(noteInput);
    const actions = document.createElement('div');
    actions.className = 'answer-bookmark-actions';
    const saveButton = document.createElement('button');
    saveButton.className = 'button button-outline';
    saveButton.type = 'submit';
    saveButton.textContent = '保存编辑';
    const deleteButton = document.createElement('button');
    deleteButton.className = 'text-button answer-bookmark-delete';
    deleteButton.type = 'button';
    deleteButton.textContent = '删除';
    const status = document.createElement('span');
    status.className = 'answer-bookmark-item-feedback';
    status.setAttribute('role', 'status');
    actions.append(saveButton, deleteButton, status);
    editForm.append(topicLabel, noteLabel, actions);
    editForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      saveButton.disabled = true;
      status.textContent = '正在保存…';
      status.dataset.kind = '';
      try {
        await request(`/api/answer-bookmarks/${encodeURIComponent(bookmark.id)}${collectionQuery()}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ topic: topicInput.value, note: noteInput.value }),
        });
        status.textContent = '已保存';
        await loadBookmarks();
      } catch (error) {
        status.textContent = error.message;
        status.dataset.kind = 'error';
      } finally {
        saveButton.disabled = false;
      }
    });
    deleteButton.addEventListener('click', async () => {
      deleteButton.disabled = true;
      status.textContent = '正在删除…';
      try {
        await request(`/api/answer-bookmarks/${encodeURIComponent(bookmark.id)}${collectionQuery()}`, {
          method: 'DELETE',
        });
        selectedIds.delete(bookmark.id);
        await loadBookmarks();
        showFeedback('已删除收藏笔记。');
      } catch (error) {
        status.textContent = error.message;
        status.dataset.kind = 'error';
        deleteButton.disabled = false;
      }
    });
    article.append(editForm);
    return article;
  }

  function renderBookmarks() {
    refreshTopicFilter();
    updateExportButton();
    const topic = elements.topicFilter.value;
    const visibleBookmarks = topic
      ? bookmarks.filter((bookmark) => (bookmark.topic || '未分类') === topic)
      : bookmarks;
    if (!visibleBookmarks.length) {
      const empty = document.createElement('div');
      empty.className = 'faq-empty-state';
      const title = document.createElement('strong');
      title.textContent = topic ? '这个主题下还没有收藏' : '还没有收藏问答';
      const detail = document.createElement('span');
      detail.textContent = '在回答下选择“收藏问答”，即可保留答案和引用。';
      empty.append(title, detail);
      elements.list.replaceChildren(empty);
      return;
    }
    elements.list.replaceChildren(...visibleBookmarks.map(renderBookmark));
  }

  async function loadBookmarks() {
    const requestVersion = ++loadVersion;
    const collection = activeCollection;
    elements.list.replaceChildren(Object.assign(document.createElement('p'), {
      className: 'faq-muted',
      textContent: '正在加载收藏…',
    }));
    try {
      const response = await request(`/api/answer-bookmarks${collectionQuery(collection)}`);
      const payload = await response.json();
      if (requestVersion !== loadVersion || collection !== activeCollection) return;
      bookmarks = payload.bookmarks || [];
      const validIds = new Set(bookmarks.map((bookmark) => bookmark.id));
      selectedIds = new Set([...selectedIds].filter((id) => validIds.has(id)));
      renderBookmarks();
    } catch (error) {
      if (requestVersion !== loadVersion || collection !== activeCollection) return;
      elements.list.replaceChildren(Object.assign(document.createElement('p'), {
        className: 'answer-bookmarks-feedback',
        textContent: error.message,
      }));
    }
  }

  function addBookmarkButton(detail) {
    const answerArea = detail.answerArea || elements.answerArea;
    const row = answerArea.querySelector('.answer-export-row') || document.createElement('div');
    row.classList.add('answer-export-row');
    if (row.querySelector('.answer-bookmark-add-button')) return;
    const button = document.createElement('button');
    button.className = 'button button-outline answer-bookmark-add-button';
    button.type = 'button';
    button.textContent = '收藏问答';
    const feedback = document.createElement('span');
    feedback.className = 'answer-export-feedback';
    feedback.setAttribute('role', 'status');
    button.addEventListener('click', async () => {
      button.disabled = true;
      button.textContent = '正在收藏…';
      feedback.textContent = '';
      try {
        await request('/api/answer-bookmarks', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            collection: detail.collection || activeCollection,
            question: detail.question || '',
            answer: detail.answer || '',
            mode: detail.mode || '',
            sources: Array.isArray(detail.sources) ? detail.sources : [],
            topic: '未分类',
            note: '',
          }),
        });
        feedback.textContent = '已收藏，可在“问答收藏”中整理主题和笔记。';
        button.textContent = '已收藏';
        if ((detail.collection || activeCollection) === activeCollection) await loadBookmarks();
      } catch (error) {
        feedback.textContent = error.message;
        feedback.dataset.kind = 'error';
        button.disabled = false;
        button.textContent = '收藏问答';
      }
    });
    row.append(button, feedback);
    if (!row.isConnected) answerArea.append(row);
  }

  async function exportSelected() {
    const ids = selectedBookmarks().map((bookmark) => bookmark.id);
    if (!ids.length) return;
    elements.exportButton.disabled = true;
    showFeedback('正在导出 Markdown…');
    try {
      const response = await request(`/api/answer-bookmarks/export${collectionQuery()}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids }),
      });
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      const disposition = response.headers.get('Content-Disposition') || '';
      link.href = url;
      link.download = disposition.match(/filename="?([^";]+)"?/i)?.[1] || 'answer-bookmarks.md';
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      showFeedback(`已导出 ${ids.length} 条笔记。`);
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      updateExportButton();
    }
  }

  elements.refreshButton.addEventListener('click', () => loadBookmarks());
  elements.topicFilter.addEventListener('change', renderBookmarks);
  elements.exportButton.addEventListener('click', exportSelected);
  window.addEventListener('answerbookmarksopen', () => {
    showFeedback('');
    loadBookmarks();
  });
  window.addEventListener('collectionchange', (event) => {
    activeCollection = event.detail?.collection || elements.collection.value || 'default';
    selectedIds.clear();
    loadBookmarks();
  });
  window.addEventListener('answerready', (event) => addBookmarkButton(event.detail || {}));
})();
