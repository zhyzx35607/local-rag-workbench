(() => {
  const browser = document.querySelector('#annotation-browser');
  const sourceText = document.querySelector('#annotation-source-text');
  const collectionKey = 'local-rag-current-collection';
  const maxInlineAskLength = 8000;

  let currentCollection = sourceText?.dataset.collection
    || new URLSearchParams(window.location.search).get('collection')
    || localStorage.getItem(collectionKey)
    || 'default';
  let documents = [];
  let documentsCollection = null;
  let searchTimer = null;
  let browserRefreshRequest = 0;
  let browserListRequest = 0;

  function node(tag, className = '', text = '') {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }

  function annotationHref(annotation) {
    if (annotation.href) return annotation.href;
    const params = new URLSearchParams({
      collection: annotation.collection || currentCollection,
      annotation: String(annotation.id),
    });
    return `/source/${encodeURIComponent(annotation.passage_id)}?${params}#annotation-${annotation.id}`;
  }

  function feedback(element, message, kind = 'success') {
    element.textContent = message;
    element.dataset.kind = kind;
    element.hidden = !message;
  }

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const contentType = response.headers.get('content-type') || '';
    const payload = contentType.includes('json') ? await response.json() : await response.text();
    if (!response.ok) {
      const detail = payload && typeof payload === 'object' ? payload.detail || payload.error : payload;
      throw new Error(detail || `请求失败（${response.status}）`);
    }
    return payload;
  }

  function currentAnnotationsUrl(parameters = {}, collection = currentCollection) {
    const query = new URLSearchParams({ collection, ...parameters });
    return `/api/annotations?${query}`;
  }

  function renderAnnotation(annotation, compact = false) {
    const item = node('article', 'annotation-item');
    item.dataset.annotationId = String(annotation.id);
    const heading = node('div', 'annotation-item-heading');
    heading.append(node('strong', '', annotation.title || annotation.source || '资料原文'));
    heading.append(node('span', 'annotation-location', annotation.location || '原文位置'));
    item.append(heading);
    item.append(node('blockquote', 'annotation-quote', annotation.quote || ''));
    item.append(node('p', 'annotation-note', annotation.note || ''));

    const actions = node('div', 'annotation-actions');
    const jump = annotation.passage_id === null || annotation.passage_id === undefined
      ? node('span', 'annotation-jump annotation-unavailable', '原文位置暂不可用')
      : node('a', 'annotation-jump', '回到原文');
    if (jump instanceof HTMLAnchorElement) {
      jump.href = annotationHref(annotation);
      if (compact) {
        jump.target = '_blank';
        jump.rel = 'noreferrer';
      } else {
        jump.addEventListener('click', (event) => {
          if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          window.history.pushState(null, '', jump.href);
          refreshReaderAnnotations();
        });
      }
    }
    actions.append(jump);
    if (!compact) {
      const edit = node('button', 'text-button annotation-edit', '编辑');
      edit.type = 'button';
      edit.addEventListener('click', () => openEditor(annotation));
      actions.append(edit);
      const remove = node('button', 'text-button annotation-delete', '删除');
      remove.type = 'button';
      remove.addEventListener('click', () => deleteAnnotation(annotation));
      actions.append(remove);
    }
    item.append(actions);
    return item;
  }

  async function loadAnnotations(parameters = {}, collection = currentCollection) {
    return request(currentAnnotationsUrl(parameters, collection));
  }

  async function loadDocuments(collection) {
    const payload = await request(`/api/documents?collection=${encodeURIComponent(collection)}`);
    return payload.documents || [];
  }

  async function listBrowserAnnotations() {
    const requestId = ++browserListRequest;
    const collection = currentCollection;
    const list = browser.querySelector('.annotation-list');
    const feedbackBox = browser.querySelector('.annotation-feedback');
    const search = browser.querySelector('#annotation-search')?.value.trim() || '';
    const documentId = browser.querySelector('#annotation-document-filter')?.value || '';
    list.replaceChildren(node('p', 'faq-muted', '正在查找批注…'));
    try {
      const parameters = {};
      if (search) parameters.query = search;
      if (documentId) parameters.document_id = documentId;
      const payload = await loadAnnotations(parameters, collection);
      if (requestId !== browserListRequest || collection !== currentCollection) return;
      const annotations = payload.annotations || [];
      feedbackBox.hidden = true;
      if (!annotations.length) {
        list.replaceChildren(node('p', 'faq-muted', search || documentId
          ? '没有找到符合条件的批注。'
          : '此知识库空间还没有批注。'));
        return;
      }
      list.replaceChildren(...annotations.map((annotation) => renderAnnotation(annotation, true)));
      feedbackBox.hidden = true;
    } catch (error) {
      if (requestId !== browserListRequest || collection !== currentCollection) return;
      list.replaceChildren();
      feedback(feedbackBox, error.message, 'error');
    }
  }

  function renderDocumentOptions(select) {
    const selectedDocumentId = select.value;
    const options = [node('option', '', '全部资料')];
    options[0].value = '';
    for (const document of documents) {
      const option = node('option', '', document.title || document.path || `资料 ${document.id}`);
      option.value = String(document.id);
      options.push(option);
    }
    select.replaceChildren(...options);
    if (options.some((option) => option.value === selectedDocumentId)) {
      select.value = selectedDocumentId;
    }
  }

  async function refreshBrowser({ documentId } = {}) {
    if (!browser) return;
    const requestId = ++browserRefreshRequest;
    const collection = currentCollection;
    ++browserListRequest;
    const list = browser.querySelector('.annotation-list');
    const feedbackBox = browser.querySelector('.annotation-feedback');
    list.replaceChildren(node('p', 'faq-muted', '正在加载批注…'));
    feedbackBox.hidden = true;
    if (documentsCollection !== collection) {
      documents = [];
      documentsCollection = null;
      renderDocumentOptions(browser.querySelector('#annotation-document-filter'));
    }
    try {
      const loadedDocuments = await loadDocuments(collection);
      if (requestId !== browserRefreshRequest || collection !== currentCollection) return;
      documents = loadedDocuments;
      documentsCollection = collection;
      const filter = browser.querySelector('#annotation-document-filter');
      renderDocumentOptions(filter);
      if (documentId !== undefined) filter.value = String(documentId);
      await listBrowserAnnotations();
    } catch (error) {
      if (requestId !== browserRefreshRequest || collection !== currentCollection) return;
      feedback(feedbackBox, error.message, 'error');
    }
  }

  async function openBrowser({ query = '', documentId = '', collection = currentCollection } = {}) {
    if (!browser) return;
    clearTimeout(searchTimer);
    currentCollection = collection || currentCollection;
    browser.querySelector('#annotation-search').value = query;
    const filter = browser.querySelector('#annotation-document-filter');
    const documentAvailable = !documentId || documents.some((document) => String(document.id) === String(documentId));
    if (documentsCollection !== currentCollection || !documentAvailable) {
      await refreshBrowser({ documentId });
      return;
    }
    filter.value = String(documentId);
    await listBrowserAnnotations();
  }

  function buildBrowser() {
    const section = node('section', 'annotation-panel');
    const heading = node('div', 'faq-subheading');
    heading.append(node('h2', '', '我的批注'));
    const toolbar = node('div', 'annotation-toolbar');
    const searchLabel = node('label', '', '搜索批注');
    const search = node('input');
    search.id = 'annotation-search';
    search.type = 'search';
    search.placeholder = '搜索摘录或批注内容';
    search.autocomplete = 'off';
    searchLabel.append(search);
    const filterLabel = node('label', '', '筛选资料');
    const filter = node('select');
    filter.id = 'annotation-document-filter';
    filterLabel.append(filter);
    toolbar.append(searchLabel, filterLabel);
    const feedbackBox = node('p', 'annotation-feedback');
    feedbackBox.hidden = true;
    feedbackBox.setAttribute('role', 'status');
    const list = node('div', 'annotation-list');
    list.setAttribute('aria-live', 'polite');
    section.append(heading, toolbar, feedbackBox, list);
    browser.replaceChildren(section);

    search.addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(listBrowserAnnotations, 180);
    });
    filter.addEventListener('change', listBrowserAnnotations);
  }

  let readerEditor;
  let readerList;
  let readerFeedback;
  let selectedRange = null;
  let editingAnnotation = null;

  function pointOffset(root, targetNode, targetOffset) {
    const range = document.createRange();
    range.setStart(root, 0);
    range.setEnd(targetNode, targetOffset);
    return Array.from(range.toString()).length;
  }

  function selectedOffsets() {
    const selection = window.getSelection();
    if (!selection || selection.isCollapsed || !sourceText.contains(selection.anchorNode)
        || !sourceText.contains(selection.focusNode)) return null;

    const range = selection.getRangeAt(0).cloneRange();
    const startOffset = pointOffset(sourceText, range.startContainer, range.startOffset);
    const endOffset = pointOffset(sourceText, range.endContainer, range.endOffset);
    const quote = range.toString();
    if (startOffset === null || endOffset === null || !quote.trim()) return null;
    return { startOffset, endOffset, quote };
  }

  function showReaderEditor(annotation = null) {
    editingAnnotation = annotation;
    const heading = readerEditor.querySelector('#annotation-editor-title');
    const text = readerEditor.querySelector('[name="annotation-note"]');
    const submit = readerEditor.querySelector('#annotation-save');
    const quote = readerEditor.querySelector('.annotation-selection-quote');
    heading.textContent = annotation ? '编辑批注' : '批注选中文字';
    quote.textContent = annotation?.quote || selectedRange?.quote || '请在原文中选择要批注的文字。';
    text.value = annotation?.note || '';
    submit.textContent = annotation ? '保存修改' : '保存批注';
    readerEditor.hidden = false;
    text.focus();
  }

  function openEditor(annotation) {
    if (sourceText) {
      showReaderEditor(annotation);
      readerEditor.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  async function deleteAnnotation(annotation) {
    if (!sourceText) return;
    try {
      await request(`/api/annotations/${encodeURIComponent(annotation.id)}?collection=${encodeURIComponent(currentCollection)}`, {
        method: 'DELETE',
      });
      if (editingAnnotation?.id === annotation.id) {
        editingAnnotation = null;
        readerEditor.hidden = true;
      }
      feedback(readerFeedback, '批注已删除。');
      await refreshReaderAnnotations();
    } catch (error) {
      feedback(readerFeedback, error.message, 'error');
    }
  }

  function textWithHighlights(text, annotations, activeId, selectionRange = null) {
    const characters = Array.from(text);
    const selected = selectionRange
      && Number.isInteger(selectionRange.start)
      && Number.isInteger(selectionRange.end)
      && selectionRange.start >= 0
      && selectionRange.end > selectionRange.start
      && selectionRange.end <= characters.length
      ? selectionRange
      : null;
    const anchoredAnnotations = annotations
      .filter((annotation) => annotation.anchored !== false
        && Number.isInteger(annotation.start_offset)
        && Number.isInteger(annotation.end_offset)
        && annotation.start_offset >= 0
        && annotation.end_offset <= characters.length
        && annotation.end_offset > annotation.start_offset);
    const byId = new Map(annotations.map((annotation) => [String(annotation.id), annotation]));
    const boundaries = [...new Set([
      0,
      characters.length,
      ...anchoredAnnotations.flatMap((annotation) => [annotation.start_offset, annotation.end_offset]),
      ...(selected ? [selected.start, selected.end] : []),
    ])]
      .sort((left, right) => left - right);
    const fragment = document.createDocumentFragment();
    let activeTargetAdded = false;
    for (let index = 0; index < boundaries.length - 1; index += 1) {
      const start = boundaries[index];
      const end = boundaries[index + 1];
      const covering = anchoredAnnotations.filter((annotation) => annotation.start_offset <= start
        && annotation.end_offset >= end);
      const segment = characters.slice(start, end).join('');
      const isSelected = Boolean(selected && start >= selected.start && end <= selected.end);
      const isActive = covering.some((annotation) => String(annotation.id) === activeId);
      if (!covering.length && !isSelected) fragment.append(document.createTextNode(segment));
      else {
        const classes = [
          covering.length ? 'annotation-highlight' : '',
          isSelected ? 'selection-return-highlight' : '',
          isActive ? 'annotation-highlight-active' : '',
        ]
          .filter(Boolean)
          .join(' ');
        const mark = node('mark', classes, segment);
        if (covering.length) {
          mark.dataset.annotationIds = covering.map((annotation) => annotation.id).join(' ');
          mark.title = covering.map((annotation) => annotation.note || annotation.quote).join('；');
          const target = byId.get(activeId);
          if (target && isActive) {
            mark.setAttribute('aria-label', `批注内容：${target.note || target.quote}`);
          }
        }
        if (isSelected && start === selected.start) mark.id = 'selection-highlight';
        if (isActive && !activeTargetAdded) {
          mark.id = `annotation-${activeId}`;
          activeTargetAdded = true;
        }
        fragment.append(mark);
      }
    }
    sourceText.replaceChildren(fragment);
  }

  async function refreshReaderAnnotations() {
    if (!sourceText) return;
    try {
      const payload = await loadAnnotations({ passage_id: sourceText.dataset.passageId });
      const annotations = payload.annotations || [];
      const activeId = new URLSearchParams(window.location.search).get('annotation') || '';
      const parameters = new URLSearchParams(window.location.search);
      const selectionStart = Number(parameters.get('selection_start'));
      const selectionEnd = Number(parameters.get('selection_end'));
      const selectedRange = Number.isInteger(selectionStart) && Number.isInteger(selectionEnd)
        && selectionEnd > selectionStart
        ? { start: selectionStart, end: selectionEnd }
        : null;
      textWithHighlights(sourceText.textContent, annotations, activeId, selectedRange);
      readerList.replaceChildren(...(annotations.length
        ? annotations.map((annotation) => renderAnnotation(annotation))
        : [node('p', 'faq-muted', '此原文还没有批注。') ]));
      if (activeId && annotations.some((annotation) => String(annotation.id) === activeId)) {
        const transcript = sourceText.closest('#source-text-view');
        if (transcript?.hidden) {
          transcript.hidden = false;
          const page = document.querySelector('#source-page-view');
          if (page) page.hidden = true;
          document.querySelectorAll('[data-source-view]').forEach((button) => {
            const active = button.dataset.sourceView === 'text';
            button.setAttribute('aria-pressed', String(active));
          });
        }
        requestAnimationFrame(() => {
          const active = sourceText.querySelector(`#annotation-${CSS.escape(activeId)}`);
          active?.scrollIntoView({ behavior: 'smooth', block: 'center' });
        });
      }
      if (selectedRange) {
        const transcript = sourceText.closest('#source-text-view');
        if (transcript?.hidden) {
          transcript.hidden = false;
          const page = document.querySelector('#source-page-view');
          if (page) page.hidden = true;
          document.querySelectorAll('[data-source-view]').forEach((button) => {
            const active = button.dataset.sourceView === 'text';
            button.setAttribute('aria-pressed', String(active));
          });
        }
        requestAnimationFrame(() => {
          const target = sourceText.querySelector('.selection-return-highlight');
          if (!target) return;
          target.scrollIntoView({ behavior: 'smooth', block: 'center' });
          const walker = document.createTreeWalker(sourceText, NodeFilter.SHOW_TEXT);
          let node;
          let position = 0;
          let startPoint = null;
          let endPoint = null;
          while ((node = walker.nextNode())) {
            const length = Array.from(node.textContent).length;
            if (!startPoint && selectionStart >= position && selectionStart <= position + length) {
              startPoint = {
                node,
                offset: Array.from(node.textContent).slice(0, selectionStart - position).join('').length,
              };
            }
            if (!endPoint && selectionEnd >= position && selectionEnd <= position + length) {
              endPoint = {
                node,
                offset: Array.from(node.textContent).slice(0, selectionEnd - position).join('').length,
              };
            }
            position += length;
          }
          if (startPoint && endPoint) {
            const range = document.createRange();
            range.setStart(startPoint.node, startPoint.offset);
            range.setEnd(endPoint.node, endPoint.offset);
            const selection = window.getSelection();
            selection?.removeAllRanges();
            selection?.addRange(range);
          }
        });
      }
    } catch (error) {
      feedback(readerFeedback, error.message, 'error');
    }
  }

  function buildReader() {
    const section = node('section', 'annotation-panel');
    section.id = 'annotation-reader';
    const heading = node('div', 'faq-subheading');
    heading.append(node('h2', '', '我的批注'));
    const select = node('button', 'button button-green', '批注选中文字');
    select.type = 'button';
    select.id = 'annotation-add-selection';
    const ask = node('button', 'button button-outline source-inline-ask', '针对选中内容提问');
    ask.type = 'button';
    ask.id = 'source-inline-ask';
    ask.disabled = true;
    ask.setAttribute('aria-describedby', 'source-inline-ask-hint');
    const askHint = node('p', 'source-inline-ask-hint', '先在上方原文中选中一段文字，再针对它提问。');
    askHint.id = 'source-inline-ask-hint';
    const editor = node('form', 'annotation-editor');
    const editorHeading = node('h3', '', '批注选中文字');
    editorHeading.id = 'annotation-editor-title';
    const quote = node('blockquote', 'annotation-quote annotation-selection-quote', '请在原文中选择要批注的文字。');
    const label = node('label', '', '我的批注');
    const textarea = node('textarea');
    textarea.name = 'annotation-note';
    textarea.rows = 3;
    textarea.maxLength = 10000;
    textarea.required = true;
    textarea.placeholder = '记录你的理解、问题或后续线索';
    label.append(textarea);
    const save = node('button', 'button button-green', '保存批注');
    save.type = 'submit';
    save.id = 'annotation-save';
    editor.append(editorHeading, quote, label, save);
    editor.hidden = true;
    const feedbackBox = node('p', 'annotation-feedback');
    feedbackBox.id = 'annotation-feedback';
    feedbackBox.setAttribute('role', 'status');
    feedbackBox.hidden = true;
    const listHeading = node('h3', '', '此处的批注');
    const list = node('div', 'annotation-list');
    section.append(heading, select, ask, askHint, editor, feedbackBox, listHeading, list);
    sourceText.closest('.source-page-workspace').append(section);

    readerEditor = editor;
    readerList = list;
    readerFeedback = feedbackBox;
    select.addEventListener('mousedown', (event) => event.preventDefault());
    select.addEventListener('click', () => {
      selectedRange = selectedOffsets();
      editingAnnotation = null;
      editor.reset();
      editor.hidden = true;
      if (!selectedRange) {
        feedback(readerFeedback, '请先在原文摘录中选择要批注的文字。', 'error');
        return;
      }
      editor.querySelector('.annotation-selection-quote').textContent = selectedRange.quote;
      showReaderEditor();
      feedback(readerFeedback, '已记录所选原文位置。');
    });
    document.addEventListener('selectionchange', () => {
      const selected = selectedOffsets();
      const length = selected ? Array.from(selected.quote).length : 0;
      ask.disabled = !selected || length > maxInlineAskLength;
      askHint.textContent = !selected
        ? '先在上方原文中选中一段文字，再针对它提问。'
        : length > maxInlineAskLength
          ? `已选中 ${length} 个字符，最多选择 ${maxInlineAskLength} 个字符后提问。`
          : `已选中 ${length} 个字符，可以开始提问。`;
    });
    ask.addEventListener('mousedown', (event) => event.preventDefault());
    ask.addEventListener('click', () => {
      const selected = selectedOffsets();
      if (!selected) {
        feedback(readerFeedback, '请先在原文摘录中选择要提问的文字。', 'error');
        return;
      }
      if (Array.from(selected.quote).length > maxInlineAskLength) {
        feedback(readerFeedback, `选中内容不能超过 ${maxInlineAskLength} 个字符，请缩小选区。`, 'error');
        return;
      }
      const passageId = sourceText.dataset.passageId;
      const collection = sourceText.dataset.collection || currentCollection;
      const token = crypto.randomUUID();
      sessionStorage.setItem(`inline-ask:${token}`, JSON.stringify({
        text: selected.quote,
        passage_id: Number(passageId),
        start_offset: selected.startOffset,
        end_offset: selected.endOffset,
      }));
      const parameters = new URLSearchParams({ collection, inline_ask: token });
      window.location.assign(`/?${parameters}`);
    });
    editor.addEventListener('submit', async (event) => {
      event.preventDefault();
      const note = textarea.value.trim();
      if (!note) {
        feedback(readerFeedback, '请填写批注内容。', 'error');
        return;
      }
      save.disabled = true;
      try {
        const passageId = Number(sourceText.dataset.passageId);
        const collection = sourceText.dataset.collection || currentCollection;
        const url = editingAnnotation
          ? `/api/annotations/${encodeURIComponent(editingAnnotation.id)}?collection=${encodeURIComponent(collection)}`
          : `/api/annotations?collection=${encodeURIComponent(collection)}`;
        const payload = editingAnnotation
          ? { note }
          : {
            passage_id: passageId,
            quote: selectedRange.quote,
            start_offset: selectedRange.startOffset,
            end_offset: selectedRange.endOffset,
            note,
          };
        await request(url, {
          method: editingAnnotation ? 'PATCH' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        selectedRange = null;
        editingAnnotation = null;
        window.getSelection()?.removeAllRanges();
        const readerUrl = new URL(window.location.href);
        readerUrl.searchParams.delete('selection_start');
        readerUrl.searchParams.delete('selection_end');
        if (readerUrl.hash === '#selection-highlight') readerUrl.hash = '';
        window.history.replaceState(window.history.state, '', readerUrl);
        editor.reset();
        editor.hidden = true;
        feedback(readerFeedback, '批注已保存，可从列表或问答来源再次打开。');
        await refreshReaderAnnotations();
      } catch (error) {
        feedback(readerFeedback, error.message, 'error');
      } finally {
        save.disabled = false;
      }
    });
  }

  async function renderRelated(container, source, collection = currentCollection) {
    if (!container || source?.id === undefined) return;
    const section = node('section', 'annotation-related');
    section.append(node('h4', '', '相关批注'));
    const list = node('div', 'annotation-list');
    section.append(list);
    container.append(section);
    try {
      const annotations = Array.isArray(source.annotations)
        ? source.annotations
        : (await loadAnnotations({ passage_id: source.id }, collection || currentCollection)).annotations || [];
      if (!annotations.length) {
        section.hidden = true;
        return;
      }
      list.replaceChildren(...annotations.map((annotation) => renderAnnotation(annotation, true)));
    } catch {
      section.hidden = true;
    }
  }

  if (browser) {
    buildBrowser();
    refreshBrowser();
    window.addEventListener('collectionchange', (event) => {
      currentCollection = event.detail?.collection || localStorage.getItem(collectionKey) || 'default';
      refreshBrowser();
    });
    window.addEventListener('annotationsview', () => refreshBrowser());
  }
  if (sourceText) {
    buildReader();
    refreshReaderAnnotations();
    window.addEventListener('popstate', refreshReaderAnnotations);
  }

  window.sourceAnnotations = {
    refresh: refreshBrowser,
    openBrowser,
    renderRelated,
  };
})();
