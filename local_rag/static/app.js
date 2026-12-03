const elements = {
  connection: document.querySelector('#connection-status'),
  collection: document.querySelector('#collection-name'),
  collectionCount: document.querySelector('#collection-count'),
  importForm: document.querySelector('#import-form'),
  folderPath: document.querySelector('#folder-path'),
  importButton: document.querySelector('#import-button'),
  importProgress: document.querySelector('#import-progress'),
  progressMessage: document.querySelector('#progress-message'),
  importFeedback: document.querySelector('#import-feedback'),
  searchForm: document.querySelector('#search-form'),
  searchQuery: document.querySelector('#search-query'),
  searchButton: document.querySelector('#search-button'),
  searchResults: document.querySelector('#search-results'),
  askForm: document.querySelector('#ask-form'),
  question: document.querySelector('#question'),
  askButton: document.querySelector('#ask-button'),
  answerArea: document.querySelector('#answer-area'),
};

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
  elements.collection.textContent = status.collection || 'Local collection';
  const documents = status.documents ?? 0;
  const passages = status.passages ?? 0;
  elements.collectionCount.textContent = `${documents} ${documents === 1 ? 'document' : 'documents'} · ${passages} passages`;
}

async function refreshStatus() {
  const status = await request('/api/status');
  renderStatus(status);
  return status;
}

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
      body: JSON.stringify({ path }),
    });
    finished = true;
    window.clearInterval(progressTimer);
    await refreshStatus();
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
    setButtonBusy(elements.importButton, false, 'Import folder');
  }
});

elements.searchForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const query = elements.searchQuery.value.trim();
  if (!query) return;
  setButtonBusy(elements.searchButton, true, 'Searching…');
  elements.searchResults.replaceChildren(node('div', 'loading-state', 'Searching indexed passages…'));
  try {
    const payload = await request(`/api/search?q=${encodeURIComponent(query)}`);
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
      body: JSON.stringify({ question }),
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

refreshStatus().catch((error) => {
  elements.connection.textContent = 'Server unavailable';
  elements.connection.dataset.state = 'error';
  elements.collection.textContent = 'Not connected';
  elements.collectionCount.textContent = error.message;
});
