(() => {
  const elements = {
    list: document.querySelector('#conversation-list'),
    detail: document.querySelector('#conversation-detail'),
    feedback: document.querySelector('#conversation-feedback'),
    create: document.querySelector('#conversation-create'),
    collection: document.querySelector('#collection-select'),
  };

  let collection = new URLSearchParams(window.location.search).get('collection') || 'default';
  let sessions = [];
  let currentSession = null;
  let listVersion = 0;
  let detailVersion = 0;
  let ensurePromise = null;

  function setFeedback(message, kind = '') {
    elements.feedback.textContent = message;
    elements.feedback.dataset.kind = kind;
    elements.feedback.hidden = !message;
  }

  async function request(path, options = {}) {
    const response = await fetch(path, options);
    let body = {};
    try {
      body = await response.json();
    } catch (_error) {
      body = {};
    }
    if (!response.ok) {
      const detail = typeof body.detail === 'string' ? body.detail : `请求失败（${response.status}）`;
      throw new Error(detail);
    }
    return body;
  }

  function collectionQuery() {
    return `collection=${encodeURIComponent(collection)}`;
  }

  function makeButton(label, className, action, id) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.textContent = label;
    button.dataset.action = action;
    button.dataset.id = String(id);
    return button;
  }

  function displayTitle(session) {
    return session.title || session.recent_question || '新建会话';
  }

  function formattedDate(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '';
    return new Intl.DateTimeFormat('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(date);
  }

  function renderList() {
    if (!sessions.length) {
      const empty = document.createElement('p');
      empty.className = 'conversation-empty';
      empty.textContent = '此知识库还没有已保存的会话。';
      elements.list.replaceChildren(empty);
      return;
    }

    const cards = sessions.map((session) => {
      const card = document.createElement('article');
      card.className = 'conversation-list-card';
      if (currentSession?.id === session.id) card.classList.add('is-active');

      const select = document.createElement('button');
      select.type = 'button';
      select.className = 'conversation-select';
      select.dataset.action = 'open';
      select.dataset.id = String(session.id);
      if (currentSession?.id === session.id) select.setAttribute('aria-current', 'true');
      select.append(
        Object.assign(document.createElement('span'), {
          className: 'conversation-list-title',
          textContent: displayTitle(session),
        }),
        Object.assign(document.createElement('span'), {
          className: 'conversation-list-preview',
          textContent: session.recent_question || '尚无问答',
        }),
        Object.assign(document.createElement('span'), {
          className: 'conversation-list-date',
          textContent: formattedDate(session.updated_at),
        }),
      );

      const actions = document.createElement('div');
      actions.className = 'conversation-list-actions';
      actions.append(
        makeButton('重命名', 'conversation-action', 'rename', session.id),
        makeButton('删除', 'conversation-action conversation-delete', 'delete', session.id),
      );
      card.append(select, actions);
      return card;
    });
    elements.list.replaceChildren(...cards);
  }

  function renderSources(sources, sessionCollection) {
    if (!sources?.length) return null;
    const list = document.createElement('ul');
    list.className = 'conversation-turn-sources';
    sources.forEach((source) => {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.className = 'conversation-source-link';
      link.href = window.localRagSourceUrl(source, sessionCollection);
      link.target = '_blank';
      link.rel = 'noreferrer';
      link.textContent = source.title || source.document || '打开引用原文';
      item.append(link);
      if (source.location) {
        const location = document.createElement('span');
        location.className = 'conversation-source-location';
        location.textContent = typeof source.location === 'string'
          ? source.location
          : source.location.label || source.location.heading || source.location.section || '';
        if (location.textContent) item.append(location);
      }
      if (source.excerpt) {
        const excerpt = document.createElement('p');
        excerpt.className = 'conversation-source-excerpt';
        excerpt.textContent = source.excerpt;
        item.append(excerpt);
      }
      list.append(item);
    });
    return list;
  }

  function renderDetail() {
    if (!currentSession) {
      const empty = document.createElement('p');
      empty.className = 'conversation-empty';
      empty.textContent = '选择一个会话，或新建会话以保存接下来的问答。';
      elements.detail.replaceChildren(empty);
      renderList();
      return;
    }

    const heading = document.createElement('div');
    heading.className = 'conversation-detail-heading';
    const titleGroup = document.createElement('div');
    const title = document.createElement('h4');
    title.className = 'conversation-detail-title';
    title.textContent = displayTitle(currentSession);
    const summary = document.createElement('p');
    summary.className = 'conversation-detail-summary';
    summary.textContent = `${currentSession.turns.length} 轮问答 · ${formattedDate(currentSession.updated_at) || '刚刚更新'}`;
    titleGroup.append(title, summary);
    const actions = document.createElement('div');
    actions.className = 'conversation-detail-actions';
    actions.append(
      makeButton('重命名', 'conversation-action', 'rename', currentSession.id),
      makeButton('删除', 'conversation-action conversation-delete', 'delete', currentSession.id),
    );
    heading.append(titleGroup, actions);

    const transcript = document.createElement('div');
    transcript.className = 'conversation-transcript';
    if (!currentSession.turns.length) {
      const empty = document.createElement('p');
      empty.className = 'conversation-empty';
      empty.textContent = '会话已创建。接下来提问会保存在这里。';
      transcript.append(empty);
    } else {
      currentSession.turns.forEach((turn, index) => {
        const article = document.createElement('article');
        article.className = 'conversation-turn';
        article.append(
          Object.assign(document.createElement('p'), {
            className: 'conversation-turn-question',
            textContent: `${index + 1}. ${turn.question}`,
          }),
          Object.assign(document.createElement('p'), {
            className: 'conversation-turn-answer',
            textContent: turn.answer,
          }),
        );
        if (turn.mode) {
          const mode = document.createElement('span');
          mode.className = 'conversation-turn-mode';
          mode.textContent = turn.mode === 'llm' ? '模型生成' : '提取式回答 · 离线';
          article.append(mode);
        }
        const sources = renderSources(turn.sources, currentSession.collection);
        if (sources) article.append(sources);
        transcript.append(article);
      });
    }
    elements.detail.replaceChildren(heading, transcript);
    renderList();
    transcript.scrollTop = transcript.scrollHeight;
  }

  async function refreshSessions() {
    const version = ++listVersion;
    const requestedCollection = collection;
    try {
      const result = await request(`/api/conversations?${collectionQuery()}`);
      if (version !== listVersion || requestedCollection !== collection) return;
      sessions = result.sessions || [];
      renderList();
    } catch (error) {
      if (version !== listVersion || requestedCollection !== collection) return;
      const empty = document.createElement('p');
      empty.className = 'conversation-empty conversation-error';
      empty.textContent = `无法加载会话：${error.message}`;
      elements.list.replaceChildren(empty);
    }
  }

  async function selectSession(sessionId) {
    const version = ++detailVersion;
    const requestedCollection = collection;
    elements.detail.replaceChildren(Object.assign(document.createElement('p'), {
      className: 'conversation-empty',
      textContent: '正在恢复会话…',
    }));
    try {
      const session = await request(`/api/conversations/${encodeURIComponent(sessionId)}?${collectionQuery()}`);
      if (version !== detailVersion || requestedCollection !== collection) return;
      currentSession = session;
      setFeedback('已恢复会话，可继续提问。');
      renderDetail();
    } catch (error) {
      if (version !== detailVersion || requestedCollection !== collection) return;
      setFeedback(error.message, 'error');
      renderDetail();
    }
  }

  async function createSession(title = '') {
    const requestedCollection = collection;
    const session = await request('/api/conversations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: requestedCollection, title }),
    });
    if (requestedCollection !== collection) return null;
    currentSession = session;
    detailVersion += 1;
    setFeedback('已新建会话。');
    renderDetail();
    void refreshSessions();
    return session;
  }

  function titleFromQuestion(question) {
    const normalized = question.trim().replace(/\s+/g, ' ');
    const characters = Array.from(normalized);
    return characters.length > 72 ? `${characters.slice(0, 72).join('')}…` : normalized;
  }

  async function ensureCurrent(question) {
    if (ensurePromise) return ensurePromise;
    ensurePromise = (async () => {
      if (!currentSession) {
        const created = await createSession(titleFromQuestion(question));
        return created?.id ?? null;
      }
      if (!currentSession.title) {
        const updated = await request(`/api/conversations/${encodeURIComponent(currentSession.id)}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ collection, title: titleFromQuestion(question) }),
        });
        if (currentSession?.id === updated.id && updated.collection === collection) {
          currentSession = updated;
          renderDetail();
          void refreshSessions();
        }
      }
      return currentSession?.id ?? null;
    })();
    try {
      return await ensurePromise;
    } finally {
      ensurePromise = null;
    }
  }

  function acceptAnswer(session) {
    if (!session || session.collection !== collection) return;
    currentSession = session;
    detailVersion += 1;
    setFeedback('回答已保存到此会话。');
    renderDetail();
    void refreshSessions();
  }

  async function renameSession(sessionId) {
    const session = currentSession?.id === sessionId
      ? currentSession
      : sessions.find((item) => item.id === sessionId);
    const title = window.prompt('请输入会话标题', session?.title || session?.recent_question || '');
    if (title === null) return;
    try {
      const updated = await request(`/api/conversations/${encodeURIComponent(sessionId)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ collection, title }),
      });
      if (currentSession?.id === sessionId) currentSession = updated;
      setFeedback('会话标题已更新。');
      renderDetail();
      await refreshSessions();
    } catch (error) {
      setFeedback(error.message, 'error');
    }
  }

  async function deleteSession(sessionId) {
    if (!window.confirm('确定删除此会话及其已保存问答吗？')) return;
    try {
      await request(`/api/conversations/${encodeURIComponent(sessionId)}?${collectionQuery()}`, {
        method: 'DELETE',
      });
      if (currentSession?.id === sessionId) {
        currentSession = null;
        detailVersion += 1;
        renderDetail();
      }
      setFeedback('会话已删除。');
      await refreshSessions();
    } catch (error) {
      setFeedback(error.message, 'error');
    }
  }

  elements.create.addEventListener('click', async () => {
    elements.create.disabled = true;
    try {
      await createSession();
    } catch (error) {
      setFeedback(error.message, 'error');
    } finally {
      elements.create.disabled = false;
    }
  });

  elements.list.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const sessionId = Number(button.dataset.id);
    if (!Number.isSafeInteger(sessionId)) return;
    if (button.dataset.action === 'open') void selectSession(sessionId);
    if (button.dataset.action === 'rename') void renameSession(sessionId);
    if (button.dataset.action === 'delete') void deleteSession(sessionId);
  });

  elements.detail.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-action]');
    if (!button) return;
    const sessionId = Number(button.dataset.id);
    if (!Number.isSafeInteger(sessionId)) return;
    if (button.dataset.action === 'rename') void renameSession(sessionId);
    if (button.dataset.action === 'delete') void deleteSession(sessionId);
  });

  window.addEventListener('collectionchange', (event) => {
    collection = event.detail?.collection || elements.collection?.value || 'default';
    currentSession = null;
    sessions = [];
    detailVersion += 1;
    renderDetail();
    setFeedback('');
    void refreshSessions();
  });

  window.conversationHistory = {
    currentId: () => currentSession?.id ?? null,
    ensureCurrent,
    acceptAnswer,
  };

  renderDetail();
})();
