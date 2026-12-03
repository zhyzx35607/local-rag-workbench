const elements = {
  connection: document.querySelector('#connection-status'),
  collectionSelect: document.querySelector('#collection-select'),
  collectionCount: document.querySelector('#collection-count'),
  createCollectionForm: document.querySelector('#create-collection-form'),
  newCollectionName: document.querySelector('#new-collection-name'),
  renameCollectionForm: document.querySelector('#rename-collection-form'),
  renamedCollectionName: document.querySelector('#renamed-collection-name'),
  renameCollectionButton: document.querySelector('#rename-collection-button'),
  deleteCollectionButton: document.querySelector('#delete-collection-button'),
  collectionFeedback: document.querySelector('#collection-feedback'),
  importForm: document.querySelector('#import-form'),
  folderPath: document.querySelector('#folder-path'),
  ocrEnabled: document.querySelector('#ocr-enabled'),
  ocrNote: document.querySelector('#ocr-note'),
  importButton: document.querySelector('#import-button'),
  importProgress: document.querySelector('#import-progress'),
  progressMessage: document.querySelector('#progress-message'),
  importFeedback: document.querySelector('#import-feedback'),
  documentList: document.querySelector('#document-list'),
  refreshDocumentsButton: document.querySelector('#refresh-documents-button'),
  searchForm: document.querySelector('#search-form'),
  searchQuery: document.querySelector('#search-query'),
  searchButton: document.querySelector('#search-button'),
  searchResults: document.querySelector('#search-results'),
  askForm: document.querySelector('#ask-form'),
  question: document.querySelector('#question'),
  filterFile: document.querySelector('#filter-file'),
  filterType: document.querySelector('#filter-type'),
  filterAfter: document.querySelector('#filter-after'),
  filterBefore: document.querySelector('#filter-before'),
  askButton: document.querySelector('#ask-button'),
  answerArea: document.querySelector('#answer-area'),
  compareForm: document.querySelector('#compare-form'),
  documentA: document.querySelector('#document-a'),
  documentB: document.querySelector('#document-b'),
  compareQuestion: document.querySelector('#compare-question'),
  compareSynthesize: document.querySelector('#compare-synthesize'),
  compareButton: document.querySelector('#compare-button'),
  compareFeedback: document.querySelector('#compare-feedback'),
  comparisonResult: document.querySelector('#comparison-result'),
  compareMode: document.querySelector('#compare-mode'),
  compareNotice: document.querySelector('#compare-notice'),
  compareSynthesis: document.querySelector('#compare-synthesis'),
  comparisonTitleA: document.querySelector('#comparison-title-a'),
  comparisonTitleB: document.querySelector('#comparison-title-b'),
  comparisonEvidenceA: document.querySelector('#comparison-evidence-a'),
  comparisonEvidenceB: document.querySelector('#comparison-evidence-b'),
  downloadComparison: document.querySelector('#download-comparison'),
};

let currentCollection = localStorage.getItem('local-rag-current-collection') || 'default';
let currentComparisonMarkdown = '';
let comparisonBusy = false;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

async function request(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.detail || payload.error || `Request failed (${response.status})`);
  }
  return payload;
}

function setButtonBusy(button, busy, label) {
  button.disabled = busy;
  const text = button.querySelector('span') || button;
  if (label) text.textContent = label;
}

function formatLocation(location) {
  if (!location) return 'Source passage';
  if (typeof location === 'string') return location;
  if (location.page !== undefined) return `Page ${location.page}`;
  if (location.heading) return location.heading;
  if (location.section) return location.section;
  return location.label || 'Source passage';
}

function sourceUrl(source) {
  return source.url || `/source/${encodeURIComponent(source.id)}`;
}

function makeSourceCard(source, compact = false, citation = '') {
  const link = node('a', compact ? 'source-card' : 'result-card');
  link.href = sourceUrl(source);
  link.target = '_blank';
  link.rel = 'noreferrer';
  const top = node('span', 'result-topline');
  top.append(
    node('span', 'result-document', source.title || source.document || 'Untitled document'),
    node('span', 'result-location', formatLocation(source.location)),
  );
  if (citation) link.append(node('span', 'citation-marker', `[${citation}]`));
  link.append(top, node('span', 'result-excerpt', source.excerpt || 'Open the cited passage in its document context.'));
  const openLabel = node('span', compact ? 'source-open' : 'source-link', compact ? 'Open cited passage' : 'Open passage');
  const arrow = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  arrow.setAttribute('viewBox', '0 0 16 16');
  arrow.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', 'M4 12 12 4M5 4h7v7');
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', 'currentColor');
  path.setAttribute('stroke-width', '1.4');
  path.setAttribute('stroke-linecap', 'round');
  path.setAttribute('stroke-linejoin', 'round');
  arrow.append(path);
  openLabel.append(arrow);
  link.append(openLabel);
  return link;
}

function showEmpty(container, title, detail) {
  const empty = node('div', 'empty-state');
  empty.append(node('span', 'empty-icon', '⌕'), node('p', '', title), node('span', '', detail));
  container.replaceChildren(empty);
}

function renderStatus(status) {
  elements.connection.textContent = 'Connected';
  elements.connection.dataset.state = 'ready';
  const documents = status.documents ?? 0;
  const passages = status.passages ?? 0;
  elements.collectionCount.textContent = `${documents} ${documents === 1 ? 'document' : 'documents'} · ${passages} passages`;
  const ocr = status.ocr || {};
  if (ocr.available) {
    elements.ocrNote.textContent = ocr.message || 'OCR is ready. Tesseract recognizes pages locally, and citations keep their page numbers.';
    elements.ocrNote.dataset.state = 'ready';
  } else {
    elements.ocrNote.textContent = ocr.message || 'Scanned PDF OCR is unavailable. Install Tesseract plus pytesseract and pypdfium2 to enable it.';
    elements.ocrNote.dataset.state = 'missing';
  }
}

async function refreshStatus() {
  const status = await request(`/api/status?collection=${encodeURIComponent(currentCollection)}`);
  renderStatus(status);
  return status;
}

function collectionChanged() {
  localStorage.setItem('local-rag-current-collection', currentCollection);
  window.dispatchEvent(new CustomEvent('collectionchange', { detail: { collection: currentCollection } }));
}

async function refreshCollections() {
  const payload = await request('/api/collections');
  const collections = payload.collections || [];
  const previous = currentCollection;
  if (!collections.some((item) => item.name === previous)) {
    currentCollection = collections.some((item) => item.name === 'default') ? 'default' : (collections[0]?.name || 'default');
  }
  elements.collectionSelect.replaceChildren(...collections.map((item) => {
    const option = node('option', '', item.name);
    option.value = item.name;
    return option;
  }));
  if (!collections.length) {
    const option = node('option', '', 'No collections');
    option.value = '';
    elements.collectionSelect.append(option);
  }
  elements.collectionSelect.value = currentCollection;
  elements.collectionSelect.disabled = !collections.length;
  elements.renameCollectionButton.disabled = currentCollection === 'default';
  elements.deleteCollectionButton.disabled = currentCollection === 'default';
  if (previous !== currentCollection) collectionChanged();
}

function showCollectionFeedback(message, kind = 'success') {
  elements.collectionFeedback.textContent = message;
  elements.collectionFeedback.dataset.kind = kind;
  elements.collectionFeedback.hidden = false;
}

function updateCompareAvailability() {
  const documentA = elements.documentA.value;
  const documentB = elements.documentB.value;
  const question = elements.compareQuestion.value.trim();
  elements.compareButton.disabled = (
    comparisonBusy || !documentA || !documentB || documentA === documentB || !question
  );
}

async function refreshDocuments() {
  const [previousA, previousB] = [elements.documentA.value, elements.documentB.value];
  const payload = await request(`/api/documents?collection=${encodeURIComponent(currentCollection)}`);
  const documents = payload.documents || [];

  function fillSelector(select, previousValue, fallbackIndex) {
    const placeholder = node('option', '', documents.length ? 'Select a document' : 'No indexed documents');
    placeholder.value = '';
    select.replaceChildren(placeholder);
    documents.forEach((document) => {
      const option = node('option', '', `${document.title} · ID ${document.id}`);
      option.value = String(document.id);
      select.append(option);
    });
    const previousExists = documents.some((document) => String(document.id) === previousValue);
    const fallback = documents[fallbackIndex];
    select.value = previousExists ? previousValue : (fallback ? String(fallback.id) : '');
  }

  fillSelector(elements.documentA, previousA, 0);
  fillSelector(elements.documentB, previousB, 1);
  const previousFile = elements.filterFile.value;
  const filePlaceholder = node('option', '', 'All files');
  filePlaceholder.value = '';
  elements.filterFile.replaceChildren(filePlaceholder);
  const typeValues = [...new Set(documents.map((document) => {
    const path = document.path || document.title || '';
    return path.includes('.') ? path.split('.').pop().toLowerCase() : '';
  }).filter(Boolean))].sort();
  elements.filterType.replaceChildren(new Option('All types', ''));
  documents.forEach((document) => {
    const option = node('option', '', document.title);
    option.value = document.path || document.title;
    elements.filterFile.append(option);
  });
  typeValues.forEach((type) => {
    const option = node('option', '', type.toUpperCase());
    option.value = type;
    elements.filterType.append(option);
  });
  elements.filterFile.value = documents.some((document) => (document.path || document.title) === previousFile) ? previousFile : '';

  if (!documents.length) {
    showEmpty(elements.documentList, 'No indexed documents', 'Import one or more documents to build your collection.');
  } else {
    elements.documentList.replaceChildren(...documents.map((document) => {
      const row = node('div', 'document-row');
      const detail = node('span', 'document-detail');
      detail.append(node('span', 'document-title', document.title));
      if (document.path) detail.append(node('span', 'document-metadata', document.path));
      const remove = node('button', 'button button-outline document-remove', 'Remove');
      remove.type = 'button';
      remove.addEventListener('click', async () => {
        if (!window.confirm(`Remove “${document.title}” from ${currentCollection}?`)) return;
        remove.disabled = true;
        try {
          await request(`/api/documents?collection=${encodeURIComponent(currentCollection)}&path=${encodeURIComponent(document.path || document.title)}`, { method: 'DELETE' });
          await refreshDocuments();
          await refreshStatus();
        } catch (error) {
          showCollectionFeedback(error.message, 'error');
          remove.disabled = false;
        }
      });
      row.append(detail, remove);
      return row;
    }));
  }
  updateCompareAvailability();
  window.dispatchEvent(new Event('documentschanged'));
}

function answerFilters() {
  return {
    collection: currentCollection,
    file: elements.filterFile.value || null,
    file_type: elements.filterType.value || null,
    modified_after: elements.filterAfter.value || null,
    modified_before: elements.filterBefore.value || null,
  };
}

elements.collectionSelect.addEventListener('change', async () => {
  currentCollection = elements.collectionSelect.value || 'default';
  collectionChanged();
  elements.collectionFeedback.hidden = true;
  try {
    await Promise.all([refreshStatus(), refreshDocuments()]);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  }
});

elements.createCollectionForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const name = elements.newCollectionName.value.trim();
  if (!name) return;
  const button = elements.createCollectionForm.querySelector('button');
  button.disabled = true;
  try {
    await request('/api/collections', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    });
    await refreshCollections();
    currentCollection = name;
    elements.collectionSelect.value = name;
    collectionChanged();
    await Promise.all([refreshStatus(), refreshDocuments()]);
    elements.newCollectionName.value = '';
    showCollectionFeedback(`Created collection “${name}”.`);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  } finally {
    button.disabled = false;
  }
});

elements.renameCollectionForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const newName = elements.renamedCollectionName.value.trim();
  if (!newName || currentCollection === 'default') return;
  setButtonBusy(elements.renameCollectionButton, true, 'Renaming…');
  try {
    await request(`/api/collections/${encodeURIComponent(currentCollection)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_name: newName }),
    });
    currentCollection = newName;
    await refreshCollections();
    elements.collectionSelect.value = newName;
    collectionChanged();
    await Promise.all([refreshStatus(), refreshDocuments()]);
    elements.renamedCollectionName.value = '';
    showCollectionFeedback(`Renamed collection to “${newName}”.`);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.renameCollectionButton, false, 'Rename');
  }
});

elements.deleteCollectionButton.addEventListener('click', async () => {
  if (currentCollection === 'default' || !window.confirm(`Delete collection “${currentCollection}” and its indexed documents?`)) return;
  elements.deleteCollectionButton.disabled = true;
  try {
    await request(`/api/collections/${encodeURIComponent(currentCollection)}`, { method: 'DELETE' });
    currentCollection = 'default';
    await refreshCollections();
    collectionChanged();
    await Promise.all([refreshStatus(), refreshDocuments()]);
    showCollectionFeedback('Collection deleted.');
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
    elements.deleteCollectionButton.disabled = currentCollection === 'default';
  }
});

elements.refreshDocumentsButton.addEventListener('click', async () => {
  try {
    await Promise.all([refreshDocuments(), refreshStatus()]);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  }
});

function renderComparisonSide(container, sources, side) {
  if (!sources.length) {
    const empty = node('div', 'comparison-empty');
    empty.append(
      node('strong', '', 'No matching evidence'),
      node('span', '', 'No passage in this document matched the question.'),
    );
    container.replaceChildren(empty);
    return;
  }
  container.replaceChildren(...sources.map((source, index) => makeSourceCard(source, true, `${side}${index + 1}`)));
}

function renderSynthesis(container, synthesis, sourcesA, sourcesB) {
  const sources = { A: sourcesA, B: sourcesB };
  const citationPattern = /\[([AB])(\d+)\]/g;
  let offset = 0;
  const children = [];
  for (const match of synthesis.matchAll(citationPattern)) {
    if (match.index > offset) children.push(document.createTextNode(synthesis.slice(offset, match.index)));
    const source = sources[match[1]][Number(match[2]) - 1];
    if (source) {
      const link = node('a', 'synthesis-citation', match[0]);
      link.href = sourceUrl(source);
      link.target = '_blank';
      link.rel = 'noreferrer';
      children.push(link);
    } else {
      children.push(document.createTextNode(match[0]));
    }
    offset = match.index + match[0].length;
  }
  if (offset < synthesis.length) children.push(document.createTextNode(synthesis.slice(offset)));
  container.replaceChildren(...children);
}

elements.importForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const path = elements.folderPath.value.trim();
  if (!path) return;
  const ocr = elements.ocrEnabled.checked;
  setButtonBusy(elements.importButton, true, 'Importing…');
  elements.importProgress.hidden = false;
  elements.importFeedback.hidden = true;
  elements.progressMessage.textContent = ocr
    ? 'Reading files and recognizing scanned PDF pages…'
    : 'Reading files and building the passage index…';

  let finished = false;
  const progressTimer = window.setInterval(async () => {
    if (finished) return;
    try {
      const status = await refreshStatus();
      const progress = status.progress;
      if (typeof progress === 'string' && progress) {
        elements.progressMessage.textContent = progress;
      } else if (progress && typeof progress === 'object' && progress.message) {
        elements.progressMessage.textContent = progress.message;
      } else if (progress && typeof progress === 'object' && progress.active) {
        const current = progress.current ? ` · ${progress.current}` : '';
        const completed = progress.total ? ` (${progress.completed || 0}/${progress.total})` : '';
        const activity = ocr ? 'Importing and recognizing pages' : 'Indexing documents';
        elements.progressMessage.textContent = `${activity}${current}${completed}…`;
      }
    } catch {
      // Keep the import request in control of the visible result.
    }
  }, 900);

  try {
    const result = await request('/api/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, collection: currentCollection, ocr }),
    });
    finished = true;
    window.clearInterval(progressTimer);
    await refreshStatus();
    await refreshDocuments();
    const feedback = `${result.imported ?? result.documents ?? 0} documents added · ${result.passages ?? 0} passages indexed`;
    const errors = (result.errors || []).map((item) => typeof item === 'string' ? item : `${item.path}: ${item.error}`);
    elements.importFeedback.textContent = errors.length ? `${feedback}. ${errors.join(' ')}` : feedback;
    elements.importFeedback.dataset.kind = errors.length ? 'error' : 'success';
    elements.importFeedback.hidden = false;
  } catch (error) {
    finished = true;
    window.clearInterval(progressTimer);
    elements.importFeedback.textContent = error.message;
    elements.importFeedback.dataset.kind = 'error';
    elements.importFeedback.hidden = false;
  } finally {
    elements.importProgress.hidden = true;
  setButtonBusy(elements.importButton, false, 'Import files');
  }
});

elements.searchForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const query = elements.searchQuery.value.trim();
  if (!query) return;
  setButtonBusy(elements.searchButton, true, 'Searching…');
  elements.searchResults.replaceChildren(node('div', 'loading-state', 'Searching indexed passages…'));
  try {
    const payload = await request(`/api/search?q=${encodeURIComponent(query)}&collection=${encodeURIComponent(currentCollection)}`);
    const results = payload.results || [];
    if (!results.length) {
      showEmpty(elements.searchResults, 'No matching passages', 'Try another phrase or import more documents.');
    } else {
      elements.searchResults.replaceChildren(...results.map((result) => makeSourceCard(result)));
    }
  } catch (error) {
    showEmpty(elements.searchResults, 'Search could not run', error.message);
  } finally {
    setButtonBusy(elements.searchButton, false, 'Search');
  }
});

elements.askForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const question = elements.question.value.trim();
  if (!question) return;
  setButtonBusy(elements.askButton, true, 'Thinking…');
  elements.answerArea.replaceChildren(node('div', 'loading-state', 'Finding relevant passages…'));
  try {
    const answer = await request('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, ...answerFilters() }),
    });
    const content = document.createElement('div');
    const mode = answer.mode === 'llm' ? 'llm' : 'extractive';
    const modeLabel = mode === 'llm' ? 'AI-generated answer' : 'Extractive answer · offline';
    const badge = node('span', 'answer-mode', modeLabel);
    badge.dataset.mode = mode;
    content.append(badge);
    if (answer.notice) content.append(node('p', 'answer-notice', answer.notice));
    content.append(node('p', 'answer-text', answer.answer || 'No answer was returned.'));
    const sources = answer.sources || [];
    if (sources.length) {
      content.append(node('h3', 'sources-heading', 'Evidence from your documents'));
      const sourceList = node('div', 'source-list');
      sourceList.append(...sources.map((source) => makeSourceCard(source, true)));
      content.append(sourceList);
    }
    elements.answerArea.replaceChildren(content);
  } catch (error) {
    const message = node('p', 'answer-error', error.message);
    elements.answerArea.replaceChildren(message);
  } finally {
    setButtonBusy(elements.askButton, false, 'Ask question');
  }
});

elements.documentA.addEventListener('change', updateCompareAvailability);
elements.documentB.addEventListener('change', updateCompareAvailability);
elements.compareQuestion.addEventListener('input', updateCompareAvailability);

elements.compareForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const question = elements.compareQuestion.value.trim();
  if (comparisonBusy || !question || !elements.documentA.value || !elements.documentB.value) return;
  comparisonBusy = true;
  setButtonBusy(elements.compareButton, true, 'Comparing…');
  currentComparisonMarkdown = '';
  elements.downloadComparison.disabled = true;
  elements.compareFeedback.hidden = true;
  elements.comparisonResult.hidden = false;
  elements.comparisonResult.querySelector('.comparison-columns').hidden = true;
  elements.compareSynthesis.textContent = '';
  elements.compareSynthesis.append(node('span', 'loading-state', 'Retrieving evidence from both documents…'));
  try {
    const comparison = await request('/api/compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        document_a_id: Number(elements.documentA.value),
        document_b_id: Number(elements.documentB.value),
        question,
        synthesize: elements.compareSynthesize.checked,
        collection: currentCollection,
      }),
    });
    currentComparisonMarkdown = comparison.markdown || '';
    elements.downloadComparison.disabled = !currentComparisonMarkdown;
    elements.compareMode.textContent = comparison.mode === 'llm' ? 'Model synthesis' : 'Evidence comparison · no model synthesis';
    elements.compareMode.dataset.mode = comparison.mode === 'llm' ? 'llm' : 'extractive';
    const sourcesA = comparison.sides.a.sources || [];
    const sourcesB = comparison.sides.b.sources || [];
    const synthesis = comparison.synthesis || 'Review the independently retrieved passages below for each document.';
    if (comparison.mode === 'llm') {
      renderSynthesis(elements.compareSynthesis, synthesis, sourcesA, sourcesB);
    } else {
      elements.compareSynthesis.textContent = synthesis;
    }
    elements.compareNotice.hidden = !comparison.notice;
    elements.compareNotice.textContent = comparison.notice || '';
    elements.comparisonTitleA.textContent = comparison.sides.a.document.title;
    elements.comparisonTitleB.textContent = comparison.sides.b.document.title;
    renderComparisonSide(elements.comparisonEvidenceA, sourcesA, 'A');
    renderComparisonSide(elements.comparisonEvidenceB, sourcesB, 'B');
    elements.comparisonResult.querySelector('.comparison-columns').hidden = false;
  } catch (error) {
    elements.comparisonResult.hidden = true;
    elements.compareFeedback.textContent = error.message;
    elements.compareFeedback.dataset.kind = 'error';
    elements.compareFeedback.hidden = false;
  } finally {
    comparisonBusy = false;
    setButtonBusy(elements.compareButton, false, 'Compare');
    updateCompareAvailability();
  }
});

elements.downloadComparison.addEventListener('click', () => {
  if (!currentComparisonMarkdown) return;
  const markdown = currentComparisonMarkdown.replace(
    /\]\((\/source\/[^)]+)\)/g,
    `](${window.location.origin}$1)`,
  );
  const file = new Blob([markdown], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(file);
  const link = node('a');
  link.href = url;
  link.download = 'document-comparison.md';
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
});

async function initializeWorkspace() {
  await refreshCollections();
  collectionChanged();
  await Promise.all([refreshStatus(), refreshDocuments()]);
}

initializeWorkspace().catch((error) => {
  elements.connection.textContent = 'Server unavailable';
  elements.connection.dataset.state = 'error';
  elements.collectionSelect.replaceChildren(new Option('Not connected', ''));
  elements.collectionSelect.disabled = true;
  elements.collectionCount.textContent = error.message;
});
