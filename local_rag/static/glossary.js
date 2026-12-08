(() => {
  const elements = {
    documents: document.querySelector('#glossary-document-list'),
    refreshDocuments: document.querySelector('#glossary-refresh-documents'),
    extract: document.querySelector('#glossary-extract-button'),
    candidates: document.querySelector('#glossary-candidates'),
    feedback: document.querySelector('#glossary-feedback'),
    createForm: document.querySelector('#glossary-create-form'),
    title: document.querySelector('#glossary-new-title'),
    create: document.querySelector('#glossary-create-button'),
    select: document.querySelector('#glossary-select'),
    search: document.querySelector('#glossary-search'),
    entries: document.querySelector('#glossary-entries'),
    entriesFeedback: document.querySelector('#glossary-entries-feedback'),
    addForm: document.querySelector('#glossary-add-form'),
    merge: document.querySelector('.glossary-merge-button'),
    exportMarkdown: document.querySelector('#glossary-export-markdown'),
    exportCsv: document.querySelector('#glossary-export-csv'),
  };

  let collection = localStorage.getItem('local-rag-current-collection') || 'default';
  let documents = [];
  let candidateEntries = [];
  let glossaryList = [];
  let currentGlossary = null;
  let searchTimer = null;
  let loadSequence = 0;
  let entriesSequence = 0;
  let busy = false;

  function node(tag, className = '', text = '') {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }

  function collectionPath() {
    return `collection=${encodeURIComponent(collection)}`;
  }

  function activeGlossaryKey() {
    return `local-rag-glossary:${collection}`;
  }

  function selectedDocumentsKey() {
    return `local-rag-glossary-sources:${collection}`;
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

  function feedback(element, message, kind = 'success') {
    element.textContent = message;
    element.dataset.kind = kind;
    element.hidden = !message;
  }

  function selectedDocumentIds() {
    return [...elements.documents.querySelectorAll('input[type="checkbox"]:checked')]
      .map((input) => Number(input.value));
  }

  function savedDocumentIds() {
    try {
      const raw = localStorage.getItem(selectedDocumentsKey());
      return raw === null ? null : JSON.parse(raw).map(Number);
    } catch {
      return null;
    }
  }

  function renderDocuments() {
    if (!documents.length) {
      elements.documents.replaceChildren(node('p', 'faq-muted', '此资料集中还没有已索引的文档。'));
      return;
    }
    const saved = savedDocumentIds();
    elements.documents.replaceChildren(...documents.map((item) => {
      const label = node('label', 'glossary-document-option');
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = String(item.id);
      checkbox.checked = saved === null || saved.includes(Number(item.id));
      checkbox.addEventListener('change', () => {
        localStorage.setItem(selectedDocumentsKey(), JSON.stringify(selectedDocumentIds()));
      });
      label.append(checkbox, node('span', '', item.title || item.path || `资料 ${item.id}`));
      return label;
    }));
  }

  async function refreshDocuments() {
    elements.documents.replaceChildren(node('p', 'faq-muted', '正在加载资料…'));
    try {
      const payload = await request(`/api/documents?${collectionPath()}`);
      documents = payload.documents || [];
      renderDocuments();
    } catch (error) {
      documents = [];
      elements.documents.replaceChildren(node('p', 'faq-muted', error.message));
    }
  }

  function sourceUrl(source) {
    if (window.localRagSourceUrl) return window.localRagSourceUrl(source, collection);
    return source.url || `/source/${encodeURIComponent(source.id)}?${collectionPath()}`;
  }

  function renderSources(sources, excerpt = '') {
    const section = node('section', 'glossary-entry-sources glossary-source');
    section.append(node('h4', '', '原文摘句与来源位置'));
    if (excerpt) section.append(node('p', 'glossary-entry-excerpt', excerpt));
    (sources || []).forEach((source) => {
      const link = node('a', 'glossary-source-link');
      link.href = sourceUrl(source);
      link.target = '_blank';
      link.rel = 'noreferrer';
      const title = source.title || source.document || '打开原文';
      const location = source.location || (source.page ? `第 ${source.page} 页` : '原文位置');
      link.append(node('strong', '', `${title} · ${location}`));
      if (source.excerpt && source.excerpt !== excerpt) link.append(node('span', '', source.excerpt));
      section.append(link);
    });
    if (!(sources || []).length) section.append(node('p', 'faq-muted', '没有可跳转的来源位置。'));
    return section;
  }

  function renderCandidates(candidates) {
    candidateEntries = candidates || [];
    elements.create.disabled = !candidateEntries.length || busy;
    if (!candidateEntries.length) {
      elements.candidates.replaceChildren(node('div', 'faq-empty-state'));
      const empty = elements.candidates.firstElementChild;
      empty.append(node('strong', '', '没有找到候选术语'), node('span', '', '可以换一组资料，或直接新建空术语表后手动添加。'));
      return;
    }
    elements.candidates.replaceChildren(...candidateEntries.map((candidate) => {
      const label = node('label', 'glossary-candidate');
      label.dataset.term = candidate.term || '';
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.checked = true;
      checkbox.value = candidate.candidate_id || candidate.term || '';
      checkbox.addEventListener('change', updateCreateAvailability);
      const details = node('span', 'glossary-candidate-text');
      details.append(node('strong', '', candidate.term || '未命名术语'));
      details.append(node('span', '', candidate.source_definition_status === 'source_defined'
        ? `原文明确定义：${candidate.source_definition}`
        : '原文未给出明确定义'));
      if (candidate.aliases?.length) details.append(node('span', '', `别名：${candidate.aliases.join('、')}`));
      if (candidate.excerpt) details.append(node('span', '', candidate.excerpt));
      label.append(checkbox, details);
      return label;
    }));
    updateCreateAvailability();
  }

  function updateCreateAvailability() {
    const anySelected = [...elements.candidates.querySelectorAll('input[type="checkbox"]')]
      .some((input) => input.checked);
    elements.create.disabled = busy || !anySelected;
  }

  async function extractCandidates() {
    const ids = selectedDocumentIds();
    if (!ids.length) {
      feedback(elements.feedback, '请先选择至少一份资料。', 'error');
      return;
    }
    busy = true;
    elements.extract.disabled = true;
    elements.extract.textContent = '正在提取…';
    feedback(elements.feedback, '正在从原文提取候选术语；不会生成原文中不存在的定义。');
    try {
      const payload = await request('/api/glossaries/candidates', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ collection, documents: ids }),
      });
      renderCandidates(payload.candidates || []);
      feedback(elements.feedback, `找到 ${candidateEntries.length} 个候选术语，请勾选要保留的词条。`);
    } catch (error) {
      renderCandidates([]);
      feedback(elements.feedback, error.message, 'error');
    } finally {
      busy = false;
      elements.extract.disabled = false;
      elements.extract.textContent = '提取候选术语';
      updateCreateAvailability();
    }
  }

  function retainedCandidates() {
    const selected = new Set([...elements.candidates.querySelectorAll('input[type="checkbox"]:checked')]
      .map((input) => input.value));
    return candidateEntries.filter((candidate) => selected.has(candidate.candidate_id || candidate.term));
  }

  function storeActiveGlossary(id) {
    if (id) localStorage.setItem(activeGlossaryKey(), id);
    else localStorage.removeItem(activeGlossaryKey());
  }

  async function createGlossary(event) {
    event.preventDefault();
    if (!elements.title.value.trim()) return;
    busy = true;
    elements.create.disabled = true;
    try {
      const glossary = await request('/api/glossaries', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ collection, title: elements.title.value.trim(), entries: retainedCandidates() }),
      });
      elements.title.value = '';
      feedback(elements.feedback, `已保存术语表“${glossary.title}”。`);
      await refreshGlossaries(glossary.id);
      elements.select.value = glossary.id;
      await loadGlossary(glossary.id);
    } catch (error) {
      feedback(elements.feedback, error.message, 'error');
    } finally {
      busy = false;
      updateCreateAvailability();
    }
  }

  function renderGlossaryOptions() {
    const options = [new Option('请选择术语表', ''), ...glossaryList.map((glossary) =>
      new Option(`${glossary.title} · ${glossary.entries} 条`, glossary.id))];
    elements.select.replaceChildren(...options);
  }

  async function refreshGlossaries(preferredId = localStorage.getItem(activeGlossaryKey())) {
    const payload = await request(`/api/glossaries?${collectionPath()}`);
    glossaryList = payload.glossaries || [];
    renderGlossaryOptions();
    const selectedId = glossaryList.some((glossary) => glossary.id === preferredId)
      ? preferredId
      : glossaryList.length === 1 ? glossaryList[0].id : '';
    elements.select.value = selectedId;
    if (selectedId) await loadGlossary(selectedId);
    else await loadGlossary('');
  }

  async function loadGlossary(id) {
    const sequence = ++loadSequence;
    currentGlossary = null;
    storeActiveGlossary(id);
    elements.select.value = id || '';
    elements.search.disabled = !id;
    elements.search.value = id ? elements.search.value : '';
    elements.addForm.querySelector('button[type="submit"]').disabled = !id;
    elements.merge.disabled = true;
    elements.exportMarkdown.disabled = !id;
    elements.exportCsv.disabled = !id;
    if (!id) {
      elements.entries.replaceChildren(node('div', 'faq-empty-state'));
      const empty = elements.entries.firstElementChild;
      empty.append(node('strong', '', '选择或创建术语表'), node('span', '', '保存后的词条可修改、合并并导出。'));
      return;
    }
    elements.entries.replaceChildren(node('p', 'faq-muted', '正在加载术语表…'));
    try {
      const glossary = await request(`/api/glossaries/${encodeURIComponent(id)}?${collectionPath()}`);
      if (sequence !== loadSequence) return;
      currentGlossary = glossary;
      await renderEntries();
    } catch (error) {
      if (sequence !== loadSequence) return;
      currentGlossary = null;
      elements.entries.replaceChildren(node('p', 'faq-muted', error.message));
    }
  }

  function explanationLabel(entry) {
    if (!entry.explanation) return '';
    if (entry.explanation_origin === 'user_added') return '用户补充解释';
    if (entry.explanation_origin === 'user_edited') return '用户修改解释';
    if (entry.explanation_origin === 'model') return '模型补充解释';
    return '补充解释';
  }

  function renderEntry(entry) {
    const article = node('article', 'glossary-entry');
    article.dataset.entryId = entry.id;
    const header = node('div', 'glossary-entry-header');
    const title = node('div', 'glossary-entry-title');
    const select = document.createElement('input');
    select.type = 'checkbox';
    select.className = 'glossary-entry-select';
    select.value = entry.id;
    select.setAttribute('aria-label', `选择 ${entry.term} 以合并`);
    select.addEventListener('change', updateMergeAvailability);
    title.append(select, node('strong', '', entry.term || '未命名术语'));
    const origin = node('span', 'glossary-entry-origin', entry.source_definition_status === 'source_defined'
      ? '原文明确定义' : '原文未明确定义');
    origin.dataset.origin = entry.source_definition_status === 'source_defined' ? 'source' : 'supplement';
    header.append(title, origin);
    article.append(header);

    const aliasesLabel = node('label', '', '别名（用逗号分隔）');
    const aliases = document.createElement('input');
    aliases.name = 'aliases';
    aliases.value = (entry.aliases || []).join('，');
    aliasesLabel.append(aliases);
    article.append(aliasesLabel);

    const explanationLabelText = explanationLabel(entry);
    const explanationLabelElement = node('label', '', explanationLabelText || '补充解释（不会视为原文定义）');
    const explanation = document.createElement('textarea');
    explanation.name = 'explanation';
    explanation.rows = 3;
    explanation.value = entry.explanation || '';
    explanationLabelElement.append(explanation);
    article.append(explanationLabelElement);

    const definition = node('section', 'glossary-entry-source-definition');
    definition.append(node('strong', '', '原文定义'));
    definition.append(node('p', '', entry.source_definition_status === 'source_defined' && entry.source_definition
      ? entry.source_definition : '原文未给出明确定义。'));
    article.append(definition, renderSources(entry.sources, entry.excerpt));

    const actions = node('div', 'glossary-entry-actions');
    const save = node('button', 'button button-green', '保存修改');
    save.type = 'button';
    save.addEventListener('click', async () => {
      save.disabled = true;
      try {
        await request(`/api/glossaries/${encodeURIComponent(currentGlossary.id)}/entries/${encodeURIComponent(entry.id)}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            collection,
            aliases: aliases.value.split(/[,，;；\n]/).map((value) => value.trim()).filter(Boolean),
            explanation: explanation.value,
          }),
        });
        feedback(elements.entriesFeedback, `“${entry.term}”的修改已保存。`);
        await loadGlossary(currentGlossary.id);
      } catch (error) {
        feedback(elements.entriesFeedback, error.message, 'error');
        save.disabled = false;
      }
    });
    actions.append(save);
    article.append(actions);
    return article;
  }

  async function renderEntries() {
    if (!currentGlossary) return;
    const sequence = loadSequence;
    const requestSequence = ++entriesSequence;
    const query = elements.search.value.trim();
    let entries;
    try {
      const payload = await request(`/api/glossaries/${encodeURIComponent(currentGlossary.id)}/entries?${collectionPath()}&query=${encodeURIComponent(query)}`);
      if (sequence !== loadSequence || requestSequence !== entriesSequence || !currentGlossary) return;
      entries = payload.entries || [];
    } catch (error) {
      if (sequence !== loadSequence || requestSequence !== entriesSequence) return;
      feedback(elements.entriesFeedback, error.message, 'error');
      return;
    }
    if (!entries.length) {
      elements.entries.replaceChildren(node('div', 'faq-empty-state'));
      const empty = elements.entries.firstElementChild;
      empty.append(node('strong', '', query ? '没有匹配的词条' : '术语表还是空的'), node('span', '', query ? '换一个术语、别名或解释关键词试试。' : '可从上方手动新增词条。'));
      elements.merge.disabled = true;
      return;
    }
    elements.entries.replaceChildren(...entries.map(renderEntry));
    updateMergeAvailability();
  }

  function updateMergeAvailability() {
    elements.merge.disabled = elements.entries.querySelectorAll('.glossary-entry-select:checked').length < 2 || busy;
  }

  async function addEntry(event) {
    event.preventDefault();
    if (!currentGlossary) return;
    const form = new FormData(elements.addForm);
    const button = elements.addForm.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      await request(`/api/glossaries/${encodeURIComponent(currentGlossary.id)}/entries`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          collection,
          term: String(form.get('term') || '').trim(),
          aliases: String(form.get('aliases') || '').split(/[,，;；\n]/).map((value) => value.trim()).filter(Boolean),
          explanation: String(form.get('explanation') || '').trim(),
          explanation_origin: 'user_added',
        }),
      });
      elements.addForm.reset();
      feedback(elements.entriesFeedback, '已新增词条；这条解释已标记为用户补充。');
      const updatedId = currentGlossary.id;
      await refreshGlossaries(updatedId);
    } catch (error) {
      feedback(elements.entriesFeedback, error.message, 'error');
    } finally {
      button.disabled = !currentGlossary;
    }
  }

  async function mergeEntries() {
    if (!currentGlossary) return;
    const ids = [...elements.entries.querySelectorAll('.glossary-entry-select:checked')].map((input) => input.value);
    if (ids.length < 2) return;
    busy = true;
    elements.merge.disabled = true;
    try {
      await request(`/api/glossaries/${encodeURIComponent(currentGlossary.id)}/merge`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ collection, target_id: ids[0], source_ids: ids.slice(1) }),
      });
      feedback(elements.entriesFeedback, '已合并所选词条；首条词条保留为主词条，来源与别名已汇总。');
      await refreshGlossaries(currentGlossary.id);
    } catch (error) {
      feedback(elements.entriesFeedback, error.message, 'error');
    } finally {
      busy = false;
      updateMergeAvailability();
    }
  }

  function exportGlossary(format) {
    if (!currentGlossary) return;
    const link = document.createElement('a');
    link.href = `/api/glossaries/${encodeURIComponent(currentGlossary.id)}/export?${collectionPath()}&format=${encodeURIComponent(format)}`;
    link.download = `${currentGlossary.title || '术语表'}.${format === 'csv' ? 'csv' : 'md'}`;
    link.hidden = true;
    document.body.append(link);
    link.click();
    link.remove();
  }

  elements.refreshDocuments.addEventListener('click', refreshDocuments);
  elements.extract.addEventListener('click', extractCandidates);
  elements.createForm.addEventListener('submit', createGlossary);
  elements.select.addEventListener('change', () => loadGlossary(elements.select.value));
  elements.search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(renderEntries, 160);
  });
  elements.addForm.addEventListener('submit', addEntry);
  elements.merge.addEventListener('click', mergeEntries);
  elements.exportMarkdown.addEventListener('click', () => exportGlossary('markdown'));
  elements.exportCsv.addEventListener('click', () => exportGlossary('csv'));
  window.addEventListener('glossariesopen', () => {
    refreshDocuments();
    refreshGlossaries().catch((error) => feedback(elements.entriesFeedback, error.message, 'error'));
  });
  window.addEventListener('collectionchange', (event) => {
    collection = event.detail?.collection || localStorage.getItem('local-rag-current-collection') || 'default';
    documents = [];
    candidateEntries = [];
    glossaryList = [];
    currentGlossary = null;
    elements.search.value = '';
    elements.candidates.replaceChildren(node('div', 'faq-empty-state'));
    const empty = elements.candidates.firstElementChild;
    empty.append(node('strong', '', '候选术语会显示在这里'), node('span', '', '选择一份或多份资料后开始提取。'));
    feedback(elements.feedback, '');
    feedback(elements.entriesFeedback, '');
    refreshDocuments();
    refreshGlossaries().catch((error) => feedback(elements.entriesFeedback, error.message, 'error'));
  });
})();
