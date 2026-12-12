const faqElements = {
  workspace: document.querySelector('.workspace'),
  pageTitle: document.querySelector('#page-title'),
  pageEyebrow: document.querySelector('.welcome-row .eyebrow'),
  welcomeCopy: document.querySelector('.welcome-copy'),
  showWorkspace: document.querySelector('#show-workspace-view'),
  showFaq: document.querySelector('#show-faq-view'),
  showStudyCards: document.querySelector('#show-study-cards-view'),
  panel: document.querySelector('#faq-builder'),
  studyPanel: document.querySelector('#study-cards-view'),
  sourceList: document.querySelector('#faq-source-list'),
  refreshSources: document.querySelector('#faq-refresh-sources'),
  buildForm: document.querySelector('#faq-build-form'),
  questions: document.querySelector('#faq-questions'),
  buildButton: document.querySelector('#faq-build-button'),
  feedback: document.querySelector('#faq-feedback'),
  addQuestion: document.querySelector('#faq-add-question'),
  items: document.querySelector('#faq-items'),
  downloadHtml: document.querySelector('#faq-download-html'),
  downloadMarkdown: document.querySelector('#faq-download-markdown'),
  collection: document.querySelector('#collection-select'),
};

let faqCollection = 'default';
let faqDocuments = [];
let faqState = { questions: '', items: [], selectedDocumentIds: null };
let faqBusy = false;

function faqNode(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function faqId() {
  return globalThis.crypto?.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function faqKey(collection = faqCollection) {
  return `local-rag-faq:${collection}`;
}

function saveFaq() {
  faqState.questions = faqElements.questions.value;
  localStorage.setItem(faqKey(), JSON.stringify(faqState));
  updateFaqDownloads();
}

function loadFaqState(collection) {
  faqCollection = collection || 'default';
  try {
    const saved = JSON.parse(localStorage.getItem(faqKey()) || '{}');
    faqState = {
      questions: typeof saved.questions === 'string' ? saved.questions : '',
      items: Array.isArray(saved.items) ? saved.items.map((item) => ({
        ...item,
        _key: item._key || `saved-${item.id ?? faqId()}`,
        generatedQuestion: item.generatedQuestion ?? item.question ?? '',
      })) : [],
      selectedDocumentIds: Array.isArray(saved.selectedDocumentIds) ? saved.selectedDocumentIds.map(Number) : null,
      generatedDocumentIds: Array.isArray(saved.generatedDocumentIds) ? saved.generatedDocumentIds.map(Number) : null,
    };
  } catch {
    faqState = { questions: '', items: [], selectedDocumentIds: null, generatedDocumentIds: null };
  }
  faqElements.questions.value = faqState.questions;
  renderFaqItems();
  updateFaqDownloads();
}

async function faqRequest(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.detail || payload.error || `请求失败（${response.status}）`);
  return payload;
}

function setFaqFeedback(message, kind = 'success') {
  faqElements.feedback.textContent = message;
  faqElements.feedback.dataset.kind = kind;
  faqElements.feedback.hidden = !message;
}

function setFaqBusy(busy) {
  faqBusy = busy;
  faqElements.buildButton.disabled = busy;
  faqElements.buildButton.querySelector('span').textContent = busy ? '正在构建…' : '构建 FAQ';
  faqElements.addQuestion.disabled = busy;
  faqElements.refreshSources.disabled = busy;
  updateFaqDownloads();
}

function selectedDocumentIds() {
  return [...faqElements.sourceList.querySelectorAll('input[type="checkbox"]:checked')]
    .map((input) => Number(input.value));
}

function renderFaqSources() {
  if (!faqDocuments.length) {
    faqElements.sourceList.replaceChildren(faqNode('p', 'faq-muted', '此资料集中还没有已索引的文档。'));
    return;
  }
  faqElements.sourceList.replaceChildren(...faqDocuments.map((document) => {
    const label = faqNode('label', 'faq-source-option');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.value = String(document.id);
    checkbox.checked = faqState.selectedDocumentIds === null || faqState.selectedDocumentIds.includes(Number(document.id));
    checkbox.addEventListener('change', () => {
      faqState.selectedDocumentIds = selectedDocumentIds();
      saveFaq();
      if (sourcesNeedBuild()) setFaqFeedback('来源选择已更改。请重新构建 FAQ 以更新答案。', 'error');
      else if (faqState.items.length) setFaqFeedback('');
      renderFaqItems();
    });
    label.append(checkbox, faqNode('span', '', document.title));
    return label;
  }));
}

async function refreshFaqSources() {
  faqElements.sourceList.replaceChildren(faqNode('p', 'faq-muted', '正在加载文档…'));
  try {
    const payload = await faqRequest(`/api/documents?collection=${encodeURIComponent(faqCollection)}`);
    faqDocuments = payload.documents || [];
    renderFaqSources();
  } catch (error) {
    faqElements.sourceList.replaceChildren(faqNode('p', 'faq-muted', error.message));
  }
}

function faqSourceHref(source) {
  return window.localRagSourceUrl(source, faqCollection);
}

function formatFaqLocation(location) {
  if (!location) return '原文片段';
  if (typeof location === 'string') return location;
  if (location.page !== undefined) return `第 ${location.page} 页`;
  return location.heading || location.section || location.label || '原文片段';
}

function itemNeedsBuild(item) {
  return item.mode === 'pending' || Boolean(item.generatedQuestion && item.question.trim() !== item.generatedQuestion.trim());
}

function sourcesNeedBuild() {
  if (!faqState.items.length || !Array.isArray(faqState.generatedDocumentIds)) return false;
  const selected = selectedDocumentIds().slice().sort((a, b) => a - b);
  const generated = faqState.generatedDocumentIds.slice().sort((a, b) => a - b);
  return selected.length !== generated.length || selected.some((id, index) => id !== generated[index]);
}

function renderFaqItems() {
  if (!faqState.items.length) {
    const empty = faqNode('div', 'faq-empty-state');
    empty.append(
      faqNode('strong', '', 'FAQ 将显示在这里'),
      faqNode('span', '', '选择来源文档并根据问题生成答案。'),
    );
    faqElements.items.replaceChildren(empty);
    updateFaqDownloads();
    return;
  }
  faqElements.items.replaceChildren(...faqState.items.map((item, index) => {
    const entry = faqNode('article', 'faq-entry');
    const header = faqNode('div', 'faq-entry-header');
    const field = faqNode('label', 'faq-question-field', '问题');
    const input = faqNode('input', 'faq-question-input');
    input.type = 'text';
    input.value = item.question || '';
    input.placeholder = '填写问题';
    const staleLabel = faqNode('small', 'faq-question-stale', '答案需要重新生成');
    staleLabel.hidden = !itemNeedsBuild(item);
    input.addEventListener('input', () => {
      item.question = input.value;
      staleLabel.hidden = !itemNeedsBuild(item);
      saveFaq();
    });
    field.append(input, staleLabel);
    const actions = faqNode('div', 'faq-entry-actions');
    const up = faqNode('button', '', '↑');
    up.type = 'button';
    up.title = '上移问题';
    up.setAttribute('aria-label', '上移问题');
    up.disabled = index === 0;
    up.addEventListener('click', () => moveFaqItem(index, -1));
    const down = faqNode('button', '', '↓');
    down.type = 'button';
    down.title = '下移问题';
    down.setAttribute('aria-label', '下移问题');
    down.disabled = index === faqState.items.length - 1;
    down.addEventListener('click', () => moveFaqItem(index, 1));
    const remove = faqNode('button', 'faq-remove-button', '×');
    remove.type = 'button';
    remove.title = '移除问题';
    remove.setAttribute('aria-label', '移除问题');
    remove.addEventListener('click', () => {
      faqState.items.splice(index, 1);
      saveFaq();
      renderFaqItems();
    });
    actions.append(up, down, remove);
    header.append(field, actions);
    entry.append(header);

    const answer = faqNode('section', 'faq-answer-review');
    answer.dataset.unanswered = item.unanswered ? 'true' : 'false';
    const answerTop = faqNode('div', 'faq-answer-topline');
    answerTop.append(faqNode('strong', '', item.unanswered ? '答案状态' : '答案'));
    if (item.unanswered) answerTop.append(faqNode('span', 'faq-unanswered-badge', '未回答'));
    answer.append(answerTop);
    answer.append(faqNode('p', '', item.answer || (item.unanswered ? '没有找到能够回答此问题的原文片段。' : '尚未生成答案。')));
    if (item.notice) answer.append(faqNode('p', 'faq-pending', item.notice));
    if (item.mode === 'pending') {
      answer.append(faqNode('p', 'faq-pending', '构建 FAQ 以生成此问题的答案。'));
    } else if (itemNeedsBuild(item)) {
      answer.append(faqNode('p', 'faq-pending', '生成答案后此问题发生了变化。请重新构建 FAQ 以更新答案。'));
    }
    if (sourcesNeedBuild()) answer.append(faqNode('p', 'faq-pending', '所选来源已更改。请重新构建 FAQ 以更新原文依据。'));
    const sources = item.sources || [];
    if (sources.length) {
      const sourceList = faqNode('div', 'faq-sources');
      sourceList.append(faqNode('h4', 'faq-sources-title', '支持此答案的原文片段'));
      sources.forEach((source) => {
        const link = faqNode('a', 'faq-source-link');
        link.href = faqSourceHref(source);
        link.target = '_blank';
        link.rel = 'noreferrer';
        link.append(
          faqNode('strong', '', source.title || source.document || '未命名文档'),
          faqNode('span', '', formatFaqLocation(source.location)),
          faqNode('small', '', source.excerpt || '在文档上下文中打开引用原文。'),
        );
        sourceList.append(link);
      });
      answer.append(sourceList);
    } else if (item.unanswered) {
      answer.append(faqNode('p', 'faq-pending', '在所选来源文档中没有找到支持此问题的原文片段。'));
    }
    entry.append(answer);
    return entry;
  }));
  updateFaqDownloads();
}

function moveFaqItem(index, direction) {
  const destination = index + direction;
  if (destination < 0 || destination >= faqState.items.length) return;
  [faqState.items[index], faqState.items[destination]] = [faqState.items[destination], faqState.items[index]];
  saveFaq();
  renderFaqItems();
}

function updateFaqDownloads() {
  const hasItems = faqState.items.length > 0;
  const hasBlankQuestion = faqState.items.some((item) => !item.question.trim());
  const hasStaleAnswer = faqState.items.some(itemNeedsBuild) || sourcesNeedBuild();
  const disabled = faqBusy || !hasItems || hasBlankQuestion || hasStaleAnswer;
  faqElements.downloadHtml.disabled = disabled;
  faqElements.downloadMarkdown.disabled = disabled;
}

function showWorkspaceView(view) {
  const showFaq = view === 'faq';
  const showStudyCards = view === 'study-cards';
  faqElements.workspace.classList.toggle('show-faq-builder', showFaq);
  faqElements.workspace.classList.toggle('show-study-cards', showStudyCards);
  faqElements.panel.hidden = !showFaq;
  faqElements.studyPanel.hidden = !showStudyCards;
  faqElements.showWorkspace.classList.toggle('is-active', !showFaq && !showStudyCards);
  faqElements.showWorkspace.setAttribute('aria-pressed', String(!showFaq && !showStudyCards));
  faqElements.showFaq.classList.toggle('is-active', showFaq);
  faqElements.showFaq.setAttribute('aria-pressed', String(showFaq));
  faqElements.showStudyCards.classList.toggle('is-active', showStudyCards);
  faqElements.showStudyCards.setAttribute('aria-pressed', String(showStudyCards));
  faqElements.pageEyebrow.textContent = showFaq ? 'FAQ 构建器' : (showStudyCards ? '学习卡片' : '文档工作台');
  faqElements.pageTitle.textContent = showFaq
    ? '构建并分享带原文依据的 FAQ。'
    : (showStudyCards ? '练习资料中的知识。' : '在资料中找到答案。');
  faqElements.welcomeCopy.textContent = showFaq
    ? '选择来源、检查有依据的答案，并下载可独立阅读的 FAQ。'
    : (showStudyCards
      ? '根据所选文档创建卡组，再结合对应原文复习答案。'
      : '搜索资料集或直接提问，每个答案都会链接到对应来源。');
  if (showFaq) {
    refreshFaqSources();
    faqElements.panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  if (showStudyCards) {
    window.dispatchEvent(new CustomEvent('studycardsview'));
    faqElements.studyPanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

async function downloadFaq(format) {
  if (faqElements.downloadHtml.disabled && format === 'html') return;
  if (faqElements.downloadMarkdown.disabled && format === 'markdown') return;
  try {
    const payload = await faqRequest('/api/faq/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        collection: faqCollection,
        format,
        items: faqState.items.map(({ _key, generatedQuestion, ...item }) => item),
      }),
    });
    const file = new Blob([payload.content || ''], { type: payload.content_type || 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(file);
    const link = faqNode('a');
    link.href = url;
    link.download = payload.filename || `faq.${format === 'html' ? 'html' : 'md'}`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    setFaqFeedback(error.message, 'error');
  }
}

faqElements.showWorkspace.addEventListener('click', () => showWorkspaceView('workspace'));
faqElements.showFaq.addEventListener('click', () => showWorkspaceView('faq'));
faqElements.showStudyCards.addEventListener('click', () => showWorkspaceView('study-cards'));
faqElements.refreshSources.addEventListener('click', refreshFaqSources);
faqElements.questions.addEventListener('input', saveFaq);
faqElements.buildForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const draftQuestions = faqElements.questions.value.split(/\r?\n/).map((question) => question.trim()).filter(Boolean);
  const questions = draftQuestions.length ? draftQuestions : faqState.items.map((item) => item.question.trim());
  if (!questions.length || questions.some((question) => !question)) {
    setFaqFeedback('请为每个 FAQ 条目填写问题后再开始构建。', 'error');
    return;
  }
  const documents = selectedDocumentIds();
  if (!documents.length) {
    setFaqFeedback('请至少选择一份来源文档。', 'error');
    return;
  }
  setFaqBusy(true);
  setFaqFeedback('正在查找来源原文片段并生成答案…');
  try {
    const payload = await faqRequest('/api/faq/build', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: faqCollection, questions, documents }),
    });
    faqState.items = (payload.items || []).map((item) => ({
      ...item,
      _key: `faq-${item.id ?? faqId()}`,
      generatedQuestion: item.question,
    }));
    faqState.questions = '';
    faqElements.questions.value = '';
    faqState.selectedDocumentIds = documents;
    faqState.generatedDocumentIds = documents;
    saveFaq();
    renderFaqItems();
    const unanswered = faqState.items.filter((item) => item.unanswered).length;
    setFaqFeedback(unanswered ? `已生成 ${faqState.items.length} 个问题 · ${unanswered} 个未回答` : `已生成 ${faqState.items.length} 个有依据的答案。`);
  } catch (error) {
    setFaqFeedback(error.message, 'error');
  } finally {
    setFaqBusy(false);
  }
});

faqElements.addQuestion.addEventListener('click', () => {
  faqState.items.push({
    id: `draft-${faqId()}`,
    _key: `draft-${faqId()}`,
    question: '', answer: '', generatedQuestion: '', unanswered: true, sources: [], mode: 'pending',
  });
  saveFaq();
  renderFaqItems();
  faqElements.items.querySelector('.faq-entry:last-child .faq-question-input')?.focus();
});
faqElements.downloadHtml.addEventListener('click', () => downloadFaq('html'));
faqElements.downloadMarkdown.addEventListener('click', () => downloadFaq('markdown'));
window.addEventListener('collectionchange', (event) => {
  loadFaqState(event.detail?.collection || faqElements.collection.value || 'default');
  refreshFaqSources();
});
window.addEventListener('documentschanged', refreshFaqSources);

if (!faqElements.collection.disabled) {
  loadFaqState(faqElements.collection.value);
  refreshFaqSources();
}
if (window.location.hash === '#faq-builder') showWorkspaceView('faq');
if (window.location.hash === '#study-cards') showWorkspaceView('study-cards');
