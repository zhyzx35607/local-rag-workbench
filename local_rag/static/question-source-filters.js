(() => {
  let collection = '';
  let documents = [];
  let selectedIds = null;
  let root;
  let search;
  let summary;
  let selectedList;
  let choices;
  let restore;
  let selectionKey;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function title(document) {
    return document.title || document.name || `资料 ${document.id}`;
  }

  function renderSelection() {
    const all = selectedIds === null;
    search.setCustomValidity('');
    summary.textContent = all
      ? `当前范围：整个知识库 · 共 ${documents.length} 份资料`
      : `当前范围：仅所选 ${selectedIds.size} 份资料`;
    summary.dataset.empty = String(!all && !selectedIds.size);
    restore.disabled = all;
    selectedList.replaceChildren();
    if (!all) {
      documents.filter((document) => selectedIds.has(document.id)).forEach((document) => {
        const remove = element('button', 'question-source-selected', `${title(document)} ×`);
        remove.type = 'button';
        remove.setAttribute('aria-label', `移除所选资料 ${title(document)}`);
        remove.addEventListener('click', () => {
          selectedIds.delete(document.id);
          renderSelection();
          renderChoices();
          search.focus();
        });
        selectedList.append(remove);
      });
      if (!selectedIds.size) {
        selectedList.append(element('p', 'question-source-empty', '尚未选择资料，请勾选资料或恢复整个知识库。'));
      }
    }
    choices.querySelectorAll('input').forEach((input) => {
      input.checked = selectedIds?.has(Number(input.value)) || false;
    });
    const nextSelectionKey = JSON.stringify(all ? null : [...selectedIds].sort((a, b) => a - b));
    if (nextSelectionKey !== selectionKey) {
      selectionKey = nextSelectionKey;
      window.dispatchEvent(new Event('questionsourceschange'));
    }
  }

  function restoreAll() {
    selectedIds = null;
    if (!root) return;
    search.value = '';
    renderChoices();
    renderSelection();
  }

  function renderChoices() {
    const query = search.value.trim().toLocaleLowerCase('zh-CN');
    const visible = documents.filter((document) => (
      `${title(document)} ${document.source || ''}`.toLocaleLowerCase('zh-CN').includes(query)
    ));
    choices.replaceChildren();
    visible.forEach((document) => {
      const label = element('label', 'question-source-option');
      const input = element('input');
      input.type = 'checkbox';
      input.value = String(document.id);
      input.checked = selectedIds?.has(document.id) || false;
      input.addEventListener('change', () => {
        if (selectedIds === null) selectedIds = new Set();
        if (input.checked) selectedIds.add(document.id);
        else selectedIds.delete(document.id);
        renderSelection();
      });
      label.append(input, element('span', '', title(document)));
      choices.append(label);
    });
    if (!visible.length) {
      choices.append(element('p', 'question-source-empty', documents.length ? '没有匹配的资料。' : '当前知识库尚未导入资料。'));
    }
  }

  function mount(container) {
    root = element('fieldset', 'question-source-filters');
    root.id = 'question-source-picker';
    root.append(element('legend', '', '搜索与问答资料范围'));
    const toolbar = element('div', 'question-source-toolbar');
    summary = element('span', 'question-source-summary');
    summary.id = 'question-source-summary';
    summary.setAttribute('aria-live', 'polite');
    restore = element('button', 'text-button question-source-restore', '清除选择（恢复整个知识库）');
    restore.id = 'question-source-restore';
    restore.type = 'button';
    restore.addEventListener('click', restoreAll);
    toolbar.append(summary, restore);
    selectedList = element('div', 'question-source-selected-list');
    search = element('input', 'question-source-search');
    search.id = 'question-source-search';
    search.type = 'search';
    search.placeholder = '搜索资料名称，勾选搜索和提问的资料';
    search.setAttribute('aria-label', '搜索可选资料名称');
    search.addEventListener('input', renderChoices);
    choices = element('div', 'question-source-options');
    choices.id = 'question-source-options';
    choices.setAttribute('role', 'group');
    choices.setAttribute('aria-label', '选择搜索与问答资料');
    const hint = element('p', 'question-source-hint', '搜索原文和普通问答共用此范围；多知识库比较不受此范围限制。');
    root.append(toolbar, hint, selectedList, search, choices);
    container.replaceChildren(root);
    renderChoices();
    renderSelection();
  }

  function reset(nextCollection) {
    collection = nextCollection;
    documents = [];
    restoreAll();
  }

  function setDocuments(nextDocuments, nextCollection) {
    if (nextCollection !== collection) reset(nextCollection);
    documents = nextDocuments;
    if (selectedIds !== null) {
      const available = new Set(documents.map((document) => document.id));
      selectedIds = new Set([...selectedIds].filter((id) => available.has(id)));
    }
    if (!root) return;
    renderChoices();
    renderSelection();
  }

  function renderScope(scope) {
    const panel = element('section', 'answer-source-scope');
    panel.setAttribute('aria-label', '本次实际检索范围');
    panel.append(element('h3', '', '实际检索范围'));
    const scopedDocuments = scope.documents || [];
    const documentCount = scope.document_count ?? scopedDocuments.length;
    panel.append(element('p', 'answer-source-scope-summary', scope.mode === 'all'
      ? `整个知识库 · ${documentCount} 份资料`
      : `仅所选 ${documentCount} 份资料`));
    if (scopedDocuments.length) {
      const list = element('ul', 'answer-source-scope-documents');
      scopedDocuments.forEach((document) => list.append(element('li', '', title(document))));
      panel.append(list);
    }
    if (Array.isArray(scope.matched_document_ids)) {
      const count = scope.matched_document_ids.length;
      const results = Number.isInteger(scope.result_count) ? ` · ${scope.result_count} 个片段` : '';
      panel.append(element('p', 'answer-source-scope-matches', count
        ? `命中 ${count} 份资料${results}`
        : '本次范围内未找到相关内容。'));
      if (!count && scope.mode === 'selected') {
        panel.append(element('p', 'answer-source-scope-recovery-hint', '不会自动扩大范围。可重新选择资料，或主动清除选择后再次搜索或提问。'));
        const actions = element('div', 'answer-source-scope-recovery');
        const reselect = element('button', 'text-button question-source-restore answer-source-scope-reselect', '重新选择资料');
        reselect.type = 'button';
        reselect.addEventListener('click', () => {
          if (!root) return;
          search.value = '';
          renderChoices();
          root.scrollIntoView({ block: 'center' });
          search.focus({ preventScroll: true });
        });
        const clear = element('button', 'text-button question-source-restore answer-source-scope-restore', '清除选择（恢复整个知识库）');
        clear.type = 'button';
        clear.addEventListener('click', restoreAll);
        actions.append(reselect, clear);
        panel.append(actions);
      }
    }
    return panel;
  }

  function canSubmit() {
    if (selectedIds === null || selectedIds.size) return true;
    search.setCustomValidity('请先选择至少一份资料，或恢复整个知识库。');
    search.reportValidity();
    return false;
  }

  window.questionSourceFilters = {
    mount,
    reset,
    setDocuments,
    restoreAll,
    documentIds: () => selectedIds === null ? null : [...selectedIds],
    canSubmit,
    renderScope,
  };
})();
