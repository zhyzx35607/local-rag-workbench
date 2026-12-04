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
  if (!response.ok) throw new Error(payload.detail || payload.error || `Request failed (${response.status})`);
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
  faqElements.buildButton.querySelector('span').textContent = busy ? 'Building…' : 'Build FAQ';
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
    faqElements.sourceList.replaceChildren(faqNode('p', 'faq-muted', 'No indexed documents in this collection yet.'));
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
      if (sourcesNeedBuild()) setFaqFeedback('Source selection changed. Rebuild the FAQ to refresh its answers.', 'error');
      else if (faqState.items.length) setFaqFeedback('');
      renderFaqItems();
    });
    label.append(checkbox, faqNode('span', '', document.title));
    return label;
  }));
}

async function refreshFaqSources() {
  faqElements.sourceList.replaceChildren(faqNode('p', 'faq-muted', 'Loading documents…'));
  try {
    const payload = await faqRequest(`/api/documents?collection=${encodeURIComponent(faqCollection)}`);
    faqDocuments = payload.documents || [];
    renderFaqSources();
  } catch (error) {
    faqElements.sourceList.replaceChildren(faqNode('p', 'faq-muted', error.message));
  }
}

function faqSourceHref(source) {
  return source.url || `/source/${encodeURIComponent(source.id)}?collection=${encodeURIComponent(faqCollection)}`;
}

function formatFaqLocation(location) {
  if (!location) return 'Source passage';
  if (typeof location === 'string') return location;
  if (location.page !== undefined) return `Page ${location.page}`;
  return location.heading || location.section || location.label || 'Source passage';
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
      faqNode('strong', '', 'Your FAQ will appear here'),
      faqNode('span', '', 'Choose source documents and build answers from your questions.'),
    );
    faqElements.items.replaceChildren(empty);
    updateFaqDownloads();
    return;
  }
  faqElements.items.replaceChildren(...faqState.items.map((item, index) => {
    const entry = faqNode('article', 'faq-entry');
    const header = faqNode('div', 'faq-entry-header');
    const field = faqNode('label', 'faq-question-field', 'Question');
    const input = faqNode('input', 'faq-question-input');
    input.type = 'text';
    input.value = item.question || '';
    input.placeholder = 'Write a question';
    const staleLabel = faqNode('small', 'faq-question-stale', 'Answer needs rebuilding');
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
    up.title = 'Move question up';
    up.setAttribute('aria-label', 'Move question up');
    up.disabled = index === 0;
    up.addEventListener('click', () => moveFaqItem(index, -1));
    const down = faqNode('button', '', '↓');
    down.type = 'button';
    down.title = 'Move question down';
    down.setAttribute('aria-label', 'Move question down');
    down.disabled = index === faqState.items.length - 1;
    down.addEventListener('click', () => moveFaqItem(index, 1));
    const remove = faqNode('button', 'faq-remove-button', '×');
    remove.type = 'button';
    remove.title = 'Remove question';
    remove.setAttribute('aria-label', 'Remove question');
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
    answerTop.append(faqNode('strong', '', item.unanswered ? 'Answer status' : 'Answer'));
    if (item.unanswered) answerTop.append(faqNode('span', 'faq-unanswered-badge', 'Unanswered'));
    answer.append(answerTop);
    answer.append(faqNode('p', '', item.answer || (item.unanswered ? 'No supporting passage answered this question.' : 'No answer generated yet.')));
    if (item.notice) answer.append(faqNode('p', 'faq-pending', item.notice));
    if (item.mode === 'pending') {
      answer.append(faqNode('p', 'faq-pending', 'Build the FAQ to generate an answer for this question.'));
    } else if (itemNeedsBuild(item)) {
      answer.append(faqNode('p', 'faq-pending', 'This question changed after its answer was generated. Rebuild the FAQ to refresh the answer.'));
    }
    if (sourcesNeedBuild()) answer.append(faqNode('p', 'faq-pending', 'The selected sources changed. Rebuild the FAQ to refresh its evidence.'));
    const sources = item.sources || [];
    if (sources.length) {
      const sourceList = faqNode('div', 'faq-sources');
      sourceList.append(faqNode('h4', 'faq-sources-title', 'Supporting passages'));
      sources.forEach((source) => {
        const link = faqNode('a', 'faq-source-link');
        link.href = faqSourceHref(source);
        link.target = '_blank';
        link.rel = 'noreferrer';
        link.append(
          faqNode('strong', '', source.title || source.document || 'Untitled document'),
          faqNode('span', '', formatFaqLocation(source.location)),
          faqNode('small', '', source.excerpt || 'Open the cited passage in its document context.'),
        );
        sourceList.append(link);
      });
      answer.append(sourceList);
    } else if (item.unanswered) {
      answer.append(faqNode('p', 'faq-pending', 'No supporting passages were found in the selected source documents.'));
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
  faqElements.pageEyebrow.textContent = showFaq ? 'FAQ BUILDER' : (showStudyCards ? 'STUDY CARDS' : 'DOCUMENT WORKSPACE');
  faqElements.pageTitle.textContent = showFaq
    ? 'Build and share an evidence-linked FAQ.'
    : (showStudyCards ? 'Practice what your sources teach.' : 'Find the answer in your files.');
  faqElements.welcomeCopy.textContent = showFaq
    ? 'Select sources, review grounded answers, and download an FAQ people can read on its own.'
    : (showStudyCards
      ? 'Build a saved deck from selected documents, then review answers with their supporting passages.'
      : 'Search your collection or ask a question. Every answer links back to its source.');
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
    setFaqFeedback('Enter a question for each FAQ item before building.', 'error');
    return;
  }
  const documents = selectedDocumentIds();
  if (!documents.length) {
    setFaqFeedback('Select at least one source document.', 'error');
    return;
  }
  setFaqBusy(true);
  setFaqFeedback('Finding source passages and building answers…');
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
    setFaqFeedback(unanswered ? `Built ${faqState.items.length} questions · ${unanswered} unanswered` : `Built ${faqState.items.length} grounded answers.`);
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

loadFaqState(faqElements.collection.value || 'default');
refreshFaqSources();
if (window.location.hash === '#faq-builder') showWorkspaceView('faq');
if (window.location.hash === '#study-cards') showWorkspaceView('study-cards');
