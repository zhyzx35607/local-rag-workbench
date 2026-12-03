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
};

let currentCollection = 'default';
let documents = [];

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

function makeSourceCard(source, compact = false) {
  const link = node('a', compact ? 'source-card' : 'result-card');
  link.href = sourceUrl(source);
  link.target = '_blank';
  link.rel = 'noreferrer';
  const top = node('span', 'result-topline');
  top.append(
    node('span', 'result-document', source.title || source.document || 'Untitled document'),
    node('span', 'result-location', formatLocation(source.location)),
  );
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
}

async function refreshStatus() {
  const status = await request(`/api/status?collection=${encodeURIComponent(currentCollection)}`);
  renderStatus(status);
  return status;
}

function collectionName(item) {
  return typeof item === 'string' ? item : item.name;
}

function setCollectionOptions(collections) {
  const names = collections.map(collectionName).filter(Boolean);
  elements.collectionSelect.replaceChildren(...names.map((name) => {
    const option = node('option', '', name);
    option.value = name;
    option.selected = name === currentCollection;
    return option;
  }));
  elements.collectionSelect.disabled = names.length === 0;
  elements.deleteCollectionButton.disabled = names.length <= 1 || currentCollection === 'default';
  elements.renameCollectionButton.disabled = currentCollection === 'default';
  elements.renamedCollectionName.disabled = currentCollection === 'default';
}

async function refreshCollections(preferred = currentCollection) {
  const payload = await request('/api/collections');
  const collections = payload.collections || [];
  const names = collections.map(collectionName);
  currentCollection = names.includes(preferred) ? preferred : (names[0] || 'default');
  setCollectionOptions(collections);
  return collections;
}

function refreshEvidenceFilters() {
  const previousFile = elements.filterFile.value;
  const previousType = elements.filterType.value;
  const types = [...new Set(documents.map((document) => document.file_type).filter(Boolean))].sort();
  elements.filterFile.replaceChildren(new Option('All files', ''));
  for (const document of documents) {
    const option = new Option(document.title || document.path, document.path);
    option.selected = document.path === previousFile;
    elements.filterFile.add(option);
  }
  if (!documents.some((document) => document.path === previousFile)) elements.filterFile.value = '';
  elements.filterType.replaceChildren(new Option('All types', ''));
  for (const type of types) elements.filterType.add(new Option(type.toUpperCase(), type));
  if (types.includes(previousType)) elements.filterType.value = previousType;
}

function renderDocuments(items) {
  documents = items || [];
  refreshEvidenceFilters();
  if (!documents.length) {
    showEmpty(elements.documentList, 'No documents indexed yet', 'Import a folder above to add source files.');
    elements.documentList.firstElementChild.classList.add('document-empty');
    return;
  }
  elements.documentList.replaceChildren(...documents.map((document) => {
    const row = node('div', 'document-row');
    const detail = node('div', 'document-detail');
    detail.append(node('strong', 'document-title', document.title || document.path));
    const metadata = [document.path, document.file_type?.toUpperCase(), document.modified_at].filter(Boolean).join(' · ');
    detail.append(node('span', 'document-metadata', metadata));
    const remove = node('button', 'button button-outline document-remove', 'Remove');
    remove.type = 'button';
    remove.addEventListener('click', async () => {
      remove.disabled = true;
      try {
        await request(`/api/documents?collection=${encodeURIComponent(currentCollection)}&path=${encodeURIComponent(document.path)}`, { method: 'DELETE' });
        await refreshDocuments();
        await refreshStatus();
      } catch (error) {
        remove.disabled = false;
        showCollectionFeedback(error.message, 'error');
      }
    });
    row.append(detail, remove);
    return row;
  }));
}

async function refreshDocuments() {
  const payload = await request(`/api/documents?collection=${encodeURIComponent(currentCollection)}`);
  renderDocuments(payload.documents || []);
}

function showCollectionFeedback(message, kind = 'success') {
  elements.collectionFeedback.textContent = message;
  elements.collectionFeedback.dataset.kind = kind;
  elements.collectionFeedback.hidden = false;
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
  currentCollection = elements.collectionSelect.value;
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
  try {
    await request('/api/collections', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }),
    });
    elements.newCollectionName.value = '';
    await refreshCollections(name);
    await Promise.all([refreshStatus(), refreshDocuments()]);
    showCollectionFeedback(`Created “${name}”`);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  }
});

elements.renameCollectionForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const newName = elements.renamedCollectionName.value.trim();
  if (!newName) return;
  try {
    await request(`/api/collections/${encodeURIComponent(currentCollection)}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ new_name: newName }),
    });
    elements.renamedCollectionName.value = '';
    await refreshCollections(newName);
    await Promise.all([refreshStatus(), refreshDocuments()]);
    showCollectionFeedback(`Renamed collection to “${newName}”`);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  }
});

elements.deleteCollectionButton.addEventListener('click', async () => {
  if (!currentCollection || !window.confirm(`Delete collection “${currentCollection}” and its index?`)) return;
  try {
    await request(`/api/collections/${encodeURIComponent(currentCollection)}`, { method: 'DELETE' });
    await refreshCollections('default');
    await Promise.all([refreshStatus(), refreshDocuments()]);
    showCollectionFeedback('Collection deleted');
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  }
});

elements.refreshDocumentsButton.addEventListener('click', () => refreshDocuments().catch((error) => showCollectionFeedback(error.message, 'error')));

elements.importForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const path = elements.folderPath.value.trim();
  if (!path) return;
  setButtonBusy(elements.importButton, true, 'Importing…');
  elements.importProgress.hidden = false;
  elements.importFeedback.hidden = true;
  elements.progressMessage.textContent = 'Reading files and building the passage index…';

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
        elements.progressMessage.textContent = `Indexing documents${current}${completed}…`;
      }
    } catch {
      // Keep the import request in control of the visible result.
    }
  }, 900);

  try {
    const result = await request('/api/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, collection: currentCollection }),
    });
    finished = true;
    window.clearInterval(progressTimer);
    await Promise.all([refreshStatus(), refreshDocuments()]);
    const feedback = `${result.imported ?? 0} changed · ${result.unchanged ?? 0} unchanged · ${result.documents ?? 0} documents in collection`;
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

async function initialize() {
  await refreshCollections('default');
  await Promise.all([refreshStatus(), refreshDocuments()]);
}

initialize().catch((error) => {
  elements.connection.textContent = 'Server unavailable';
  elements.connection.dataset.state = 'error';
  elements.collectionSelect.replaceChildren(new Option('Not connected', ''));
  elements.collectionSelect.disabled = true;
  elements.collectionCount.textContent = error.message;
});
