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
  importKind: document.querySelector('#import-kind'),
  importTitle: document.querySelector('#import-title'),
  importDescription: document.querySelector('#import-description'),
  folderPath: document.querySelector('#folder-path'),
  folderPathLabel: document.querySelector('#folder-path-label'),
  ocrControls: document.querySelector('#ocr-controls'),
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
  tableUploadForm: document.querySelector('#table-upload-form'),
  tableFile: document.querySelector('#table-file'),
  tablePreviewButton: document.querySelector('#table-preview-button'),
  tableFeedback: document.querySelector('#table-feedback'),
  tableControls: document.querySelector('#table-controls'),
  tableSheetLabel: document.querySelector('#table-sheet-label'),
  tableSheet: document.querySelector('#table-sheet'),
  tableSummary: document.querySelector('#table-summary'),
  tablePreview: document.querySelector('#table-preview'),
  tableColumnPreviewList: document.querySelector('#table-column-preview-list'),
  tableAnswer: document.querySelector('#table-answer'),
  showTablesView: document.querySelector('#show-tables-view'),
  showStudyCardsView: document.querySelector('#show-study-cards-view'),
  tablesPanel: document.querySelector('#tables-view'),
  tableList: document.querySelector('#table-list'),
  refreshTablesButton: document.querySelector('#refresh-tables-button'),
  tablePageSummary: document.querySelector('#table-page-summary'),
  tablePreviousButton: document.querySelector('#table-page-previous'),
  tableNextButton: document.querySelector('#table-page-next'),
  tableCalculateForm: document.querySelector('#table-calculate-form'),
  tableOperation: document.querySelector('#table-operation'),
  tableMetricLabel: document.querySelector('#table-metric-label'),
  tableMetric: document.querySelector('#table-metric'),
  tableGroupBy: document.querySelector('#table-group-by'),
  tableFilterColumn: document.querySelector('#table-filter-column'),
  tableFilterOperator: document.querySelector('#table-filter-operator'),
  tableFilterValue: document.querySelector('#table-filter-value'),
  tablePlan: document.querySelector('#table-plan'),
  tableCalculateButton: document.querySelector('#table-calculate-button'),
  showWorkspaceView: document.querySelector('#show-workspace-view'),
  showFaqView: document.querySelector('#show-faq-view'),
  showBatchAnswersView: document.querySelector('#show-batch-answers-view'),
  batchPanel: document.querySelector('#batch-answers'),
  batchQuestionSet: document.querySelector('#batch-question-set'),
  batchOffline: document.querySelector('#batch-offline'),
  batchAnswerForm: document.querySelector('#batch-answer-form'),
  batchRunButton: document.querySelector('#batch-run-button'),
  batchFeedback: document.querySelector('#batch-feedback'),
  batchRunList: document.querySelector('#batch-run-list'),
  batchRunMatrix: document.querySelector('#batch-run-matrix'),
  batchRefreshRuns: document.querySelector('#batch-refresh-runs'),
  batchExportActions: document.querySelector('#batch-export-actions'),
};

let currentCollection = localStorage.getItem('local-rag-current-collection') || 'default';
let currentComparisonMarkdown = '';
let currentAnswerForExport = null;
let comparisonBusy = false;
let currentTableId = null;
let currentTable = null;
let currentTables = [];
let currentTableSheet = null;
let currentTableOffset = 0;
let currentBatchRun = null;
let batchRuns = [];
let batchBusyIndex = null;

const TABLE_PAGE_SIZE = 50;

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
  return window.localRagSourceUrl(source, currentCollection);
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

function showTableFeedback(message, kind = 'success') {
  elements.tableFeedback.textContent = message;
  elements.tableFeedback.dataset.kind = kind;
  elements.tableFeedback.hidden = !message;
}

function tablePath(collection) {
  return `/api/collections/${encodeURIComponent(collection)}/tables`;
}

function tableColumns(columns) {
  return (columns || []).map((column) => typeof column === 'string' ? column : column.name);
}

function setSelectOptions(select, options, firstLabel = '') {
  const entries = [];
  if (firstLabel) entries.push(new Option(firstLabel, ''));
  options.forEach((option) => {
    const value = typeof option === 'string' ? option : option.name;
    const label = typeof option === 'string' ? option : `${option.name} · ${option.type || 'TEXT'}`;
    entries.push(new Option(label, value));
  });
  select.replaceChildren(...entries);
}

function renderTableColumns(columns, previewRows) {
  elements.tableColumnPreviewList.replaceChildren(...columns.map((column) => {
    const item = node('div', 'table-column-chip');
    const sample = previewRows?.[0]?.[column.name];
    item.append(
      node('strong', '', column.name),
      node('span', '', `${column.type || 'TEXT'} · ${sample === null || sample === undefined || sample === '' ? 'Blank sample' : sample}`),
    );
    return item;
  }));
}

function renderTableList(tables) {
  if (!tables.length) {
    elements.tableList.replaceChildren(node('p', 'faq-muted', 'No tables in this collection yet. Add a CSV or XLSX workbook above.'));
    return;
  }
  elements.tableList.replaceChildren(...tables.map((table) => {
    const button = node('button', 'table-library-item');
    button.type = 'button';
    button.classList.toggle('is-selected', currentTableId === table.table_id);
    button.append(
      node('strong', '', table.filename),
      node('span', '', `${table.format.toUpperCase()} · ${table.row_count ?? '—'} rows`),
    );
    button.addEventListener('click', () => selectTable(table));
    return button;
  }));
}

async function refreshTableList(preferredId = currentTableId) {
  elements.tableList.replaceChildren(node('p', 'faq-muted', 'Loading tables…'));
  const payload = await request(`${tablePath(currentCollection)}`);
  const tables = payload.tables || [];
  currentTables = tables;
  currentTable = tables.find((table) => table.table_id === preferredId) || null;
  currentTableId = currentTable?.table_id || null;
  renderTableList(tables);
  if (currentTable) {
    await loadTablePreview(currentTableSheet || currentTable.sheet || undefined);
  } else if (tables.length) {
    await selectTable(tables[0]);
  } else {
    elements.tableControls.hidden = true;
    elements.tableAnswer.replaceChildren();
  }
}

async function selectTable(table) {
  currentTable = table;
  currentTableId = table.table_id;
  currentTableSheet = table.sheet || null;
  currentTableOffset = 0;
  renderTableList(currentTables);
  await loadTablePreview(table.sheet || undefined);
}

function updateTablePlan() {
  const operation = elements.tableOperation.value;
  const metric = elements.tableMetric.value;
  const groupBy = elements.tableGroupBy.value;
  const filterColumn = elements.tableFilterColumn.value;
  const filterValue = elements.tableFilterValue.value.trim();
  const labels = { sum: 'Sum', avg: 'Average', count: 'Count rows', rows: 'Show matching rows' };
  const parts = [labels[operation] || 'Calculate'];
  if (metric && ['sum', 'avg'].includes(operation)) parts[0] += ` of ${metric}`;
  if (groupBy) parts.push(`grouped by ${groupBy}`);
  if (filterColumn && filterValue) {
    const operator = elements.tableFilterOperator.selectedOptions[0]?.textContent || 'is';
    parts.push(`where ${filterColumn} ${operator} “${filterValue}”`);
  }
  elements.tablePlan.textContent = `${parts.join(' · ')}.`;
  const needsMetric = ['sum', 'avg'].includes(operation);
  elements.tableMetricLabel.hidden = !needsMetric;
  elements.tableMetric.required = needsMetric;
  elements.tableCalculateButton.disabled = needsMetric && !metric;
}

function renderTableRows(payload) {
  const columns = tableColumns(payload.columns);
  const header = node('tr');
  header.append(node('th', '', 'Source row'));
  columns.forEach((name) => header.append(node('th', '', name)));
  const head = node('thead');
  head.append(header);
  const body = node('tbody');
  (payload.rows || []).forEach((sourceRow) => {
    const row = node('tr');
    const numberCell = node('td');
    const sourceLink = node('a', 'table-source-link', `Row ${sourceRow.source_row}`);
    sourceLink.href = sourceRow.source_url || `/table-source/${encodeURIComponent(currentTableId)}/${encodeURIComponent(sourceRow.source_row)}?sheet=${encodeURIComponent(elements.tableSheet.value || '')}`;
    sourceLink.target = '_blank';
    sourceLink.rel = 'noreferrer';
    numberCell.append(sourceLink);
    row.append(numberCell);
    columns.forEach((name) => {
      const cell = node('td');
      const value = sourceRow[name];
      const isBlank = value === null || value === undefined || value === '';
      const link = node('a', `table-cell-link${isBlank ? ' is-blank' : ''}`, isBlank ? '—' : String(value));
      if (isBlank) link.setAttribute('aria-label', `Blank cell in ${name}, row ${sourceRow.source_row}`);
      link.href = sourceRow.cell_urls?.[name] || sourceRow.source_url || `/table-source/${encodeURIComponent(currentTableId)}/${encodeURIComponent(sourceRow.source_row)}?sheet=${encodeURIComponent(elements.tableSheet.value || '')}&cell=${encodeURIComponent(name)}`;
      link.target = '_blank';
      link.rel = 'noreferrer';
      cell.append(link);
      row.append(cell);
    });
    body.append(row);
  });
  if (!payload.rows?.length) {
    const empty = node('tr');
    const cell = node('td', 'table-empty-cell', 'No rows are available on this page.');
    cell.colSpan = columns.length + 1;
    empty.append(cell);
    body.append(empty);
  }
  const table = node('table', 'table-preview-grid');
  table.append(head, body);
  elements.tablePreview.replaceChildren(table);
  const start = payload.row_count ? payload.offset + 1 : 0;
  const end = Math.min(payload.offset + payload.rows.length, payload.row_count);
  elements.tablePageSummary.textContent = `${start}–${end} of ${payload.row_count} rows`;
  elements.tablePreviousButton.disabled = payload.offset <= 0;
  elements.tableNextButton.disabled = payload.offset + payload.limit >= payload.row_count;
}

async function loadTableRows() {
  if (!currentTableId) return;
  const query = new URLSearchParams({
    offset: String(currentTableOffset),
    limit: String(TABLE_PAGE_SIZE),
  });
  if (elements.tableSheet.value) query.set('sheet', elements.tableSheet.value);
  elements.tablePreview.replaceChildren(node('div', 'loading-state', 'Loading rows…'));
  const payload = await request(`/api/tables/${encodeURIComponent(currentTableId)}/rows?${query}`);
  renderTableRows(payload);
}

async function loadTablePreview(sheet) {
  if (!currentTableId) return;
  const query = new URLSearchParams();
  if (sheet) query.set('sheet', sheet);
  const suffix = query.size ? `?${query}` : '';
  const preview = await request(`/api/tables/${encodeURIComponent(currentTableId)}/preview${suffix}`);
  const sheets = preview.sheets || [];
  setSelectOptions(elements.tableSheet, sheets);
  elements.tableSheetLabel.hidden = preview.format !== 'xlsx';
  elements.tableSheet.value = preview.sheet || sheets[0] || '';
  currentTableSheet = preview.sheet || null;
  elements.tableSummary.textContent = `${preview.filename} · ${preview.row_count} rows · ${preview.columns.length} columns`;
  renderTableColumns(preview.columns, preview.preview || []);
  const numericColumns = preview.columns.filter((column) => column.type === 'NUMBER');
  setSelectOptions(elements.tableMetric, numericColumns);
  setSelectOptions(elements.tableGroupBy, preview.columns, 'No grouping');
  setSelectOptions(elements.tableFilterColumn, preview.columns, 'No filter');
  for (const option of elements.tableOperation.options) {
    if (option.value === 'sum' || option.value === 'avg') option.disabled = numericColumns.length === 0;
  }
  if (!numericColumns.length && ['sum', 'avg'].includes(elements.tableOperation.value)) {
    elements.tableOperation.value = 'count';
  }
  elements.tableControls.hidden = false;
  elements.tableFeedback.hidden = true;
  currentTableOffset = 0;
  updateTablePlan();
  await loadTableRows();
}

function tableSourceUrl(source, cell) {
  if (source.cell_urls?.[cell]) return source.cell_urls[cell];
  const base = source.url || '#';
  const separator = base.includes('?') ? '&' : '?';
  return cell ? `${base}${separator}cell=${encodeURIComponent(cell)}` : base;
}

function renderTableAnswer(result) {
  const content = document.createDocumentFragment();
  content.append(node('p', 'table-answer-text', result.answer || 'No answer was returned.'));

  if (result.calculation) {
    const calculation = node('section', 'table-calculation');
    calculation.append(node('h3', 'table-calculation-title', 'Calculated from source rows'));
    const description = [result.calculation.operation, result.calculation.metric, result.calculation.group_by]
      .filter(Boolean).join(' · ');
    if (description) calculation.append(node('p', 'table-calculation-description', description));
    content.append(calculation);
  }

  if (result.rows?.length) {
    const columns = (result.columns || Object.keys(result.rows[0])).map((column) =>
      typeof column === 'string' ? column : column.name,
    );
    const header = node('tr');
    header.append(...columns.map((name) => node('th', '', name)));
    const tableHead = node('thead');
    tableHead.append(header);
    const tableBody = node('tbody');
    result.rows.forEach((row) => {
      const rowElement = node('tr');
      rowElement.append(...columns.map((name) => node('td', '', row[name] === null || row[name] === undefined || row[name] === '' ? '—' : row[name])));
      tableBody.append(rowElement);
    });
    const table = node('table', 'table-preview-grid table-result-grid');
    table.append(tableHead, tableBody);
    const tableWrap = node('div', 'table-scroll');
    tableWrap.append(table);
    content.append(tableWrap);
  }

  if (result.csv_url) {
    const download = node('a', 'button button-outline table-download', 'Download result CSV');
    download.href = result.csv_url;
    download.download = '';
    content.append(download);
  }

  if (result.source_rows?.length) {
    const sources = node('section', 'table-sources');
    sources.append(node('h3', '', `Source evidence · ${result.source_rows.length} rows`));
    const sourceList = node('div', 'table-source-list');
    result.source_rows.forEach((source) => {
      const row = node('article', 'table-source-row');
      const rowLink = node('a', 'table-source-row-link', `${source.title || currentTable?.filename || 'Source table'} · ${source.location || `Row ${source.row}`}`);
      rowLink.href = source.url || '#';
      rowLink.target = '_blank';
      rowLink.rel = 'noreferrer';
      row.append(rowLink);
      const cells = source.cells || [];
      if (cells.length) {
        const cellLinks = node('div', 'table-source-cells');
        cells.forEach((cellName) => {
          const link = node('a', 'table-source-cell-link', `${cellName}: ${source.values?.[cellName] ?? ''}`);
          link.href = tableSourceUrl(source, cellName);
          link.target = '_blank';
          link.rel = 'noreferrer';
          cellLinks.append(link);
        });
        row.append(cellLinks);
      }
      sourceList.append(row);
    });
    sources.append(sourceList);
    content.append(sources);
  }
  elements.tableAnswer.replaceChildren(content);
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
  elements.answerArea.replaceChildren();
  const answerPlaceholder = node('div', 'answer-placeholder');
  answerPlaceholder.append(
    node('span', 'answer-spark', '✳'),
    node('p', '', 'Your answer will appear here with links to its source passages.'),
  );
  elements.answerArea.append(answerPlaceholder);
  showEmpty(elements.searchResults, 'Search your imported passages', 'Results include the original document location.');
  window.dispatchEvent(new CustomEvent('collectionchange', { detail: { collection: currentCollection } }));
}

function setWorkspaceView(view) {
  const showFaq = view === 'faq';
  const showBatch = view === 'batch';
  const showTables = view === 'tables';
  const showStudyCards = view === 'study-cards';
  const workspace = document.querySelector('.workspace');
  workspace.classList.toggle('show-faq-builder', showFaq);
  workspace.classList.toggle('show-study-cards', showStudyCards);
  workspace.classList.toggle('show-batch-answers', showBatch);
  workspace.classList.toggle('show-tables', showTables);
  document.querySelector('#faq-builder').hidden = !showFaq;
  document.querySelector('#study-cards-view').hidden = !showStudyCards;
  elements.batchPanel.hidden = !showBatch;
  elements.tablesPanel.hidden = !showTables;
  elements.showWorkspaceView.classList.toggle('is-active', !showFaq && !showBatch && !showTables && !showStudyCards);
  elements.showWorkspaceView.setAttribute('aria-pressed', String(!showFaq && !showBatch && !showTables && !showStudyCards));
  elements.showTablesView.classList.toggle('is-active', showTables);
  elements.showTablesView.setAttribute('aria-pressed', String(showTables));
  elements.showFaqView.classList.toggle('is-active', showFaq);
  elements.showFaqView.setAttribute('aria-pressed', String(showFaq));
  elements.showBatchAnswersView.classList.toggle('is-active', showBatch);
  elements.showBatchAnswersView.setAttribute('aria-pressed', String(showBatch));
  elements.showStudyCardsView.classList.toggle('is-active', showStudyCards);
  elements.showStudyCardsView.setAttribute('aria-pressed', String(showStudyCards));
  if (showBatch) {
    document.querySelector('#page-title').textContent = 'Answer the same questions across your collection.';
    document.querySelector('.welcome-row .eyebrow').textContent = 'BATCH ANSWERS';
    document.querySelector('.welcome-copy').textContent = 'Save cited answers, rerun one question, and export the result.';
    refreshBatchRuns().catch((error) => showBatchFeedback(error.message, 'error'));
  } else if (showTables) {
    document.querySelector('#page-title').textContent = 'Explore tables in your collection.';
    document.querySelector('.welcome-row .eyebrow').textContent = 'TABLES';
    document.querySelector('.welcome-copy').textContent = 'Browse spreadsheet rows, calculate filtered summaries, and open the source cells.';
    refreshTableList().catch((error) => showTableFeedback(error.message, 'error'));
  } else if (showStudyCards) {
    document.querySelector('#page-title').textContent = 'Practice what your sources teach.';
    document.querySelector('.welcome-row .eyebrow').textContent = 'STUDY CARDS';
    document.querySelector('.welcome-copy').textContent = 'Build a saved deck from selected documents, then review answers with their supporting passages.';
  } else if (showFaq) {
    document.querySelector('#page-title').textContent = 'Build and share an evidence-linked FAQ.';
    document.querySelector('.welcome-row .eyebrow').textContent = 'FAQ BUILDER';
    document.querySelector('.welcome-copy').textContent = 'Select sources, review grounded answers, and download an FAQ people can read on its own.';
  } else {
    document.querySelector('#page-title').textContent = 'Find the answer in your files.';
    document.querySelector('.welcome-row .eyebrow').textContent = 'DOCUMENT WORKSPACE';
    document.querySelector('.welcome-copy').textContent = 'Search your collection or ask a question. Every answer links back to its source.';
  }
}

function showBatchFeedback(message, kind = 'success') {
  elements.batchFeedback.textContent = message;
  elements.batchFeedback.dataset.kind = kind;
  elements.batchFeedback.hidden = !message;
}

function batchSourceLink(source, runCollection) {
  const card = node('div', 'batch-source');
  const title = source.title || source.document || 'Untitled source';
  const location = formatLocation(source.location);
  const sourceAnchor = node('a', 'batch-source-title', title);
  sourceAnchor.href = window.localRagSourceUrl(source, runCollection);
  sourceAnchor.target = '_blank';
  sourceAnchor.rel = 'noreferrer';
  card.append(sourceAnchor);
  if (source.page) {
    const pageAnchor = node('a', 'batch-page-link', `Page ${source.page}`);
    pageAnchor.href = source.file_type === 'pdf'
      ? `/source/${encodeURIComponent(source.id)}/pdf?collection=${encodeURIComponent(runCollection)}#page=${encodeURIComponent(source.page)}&toolbar=0&view=FitH`
      : sourceAnchor.href;
    pageAnchor.target = '_blank';
    pageAnchor.rel = 'noreferrer';
    card.append(pageAnchor);
  } else {
    card.append(node('span', 'batch-source-location', location));
  }
  if (source.excerpt) card.append(node('p', 'batch-source-excerpt', source.excerpt));
  return card;
}

function renderBatchRuns() {
  if (!batchRuns.length) {
    elements.batchRunList.replaceChildren(node('p', 'faq-muted', 'No saved runs in this collection yet.'));
    return;
  }
  elements.batchRunList.replaceChildren(...batchRuns.map((summary) => {
    const button = node('button', 'batch-run-option');
    button.type = 'button';
    button.classList.toggle('is-selected', currentBatchRun?.id === summary.id);
    button.append(
      node('strong', '', summary.name || 'Question set'),
      node('span', '', `${summary.count ?? summary.questions ?? 0} questions`),
      node('small', '', summary.created_at || ''),
    );
    button.addEventListener('click', () => loadBatchRun(summary.id));
    return button;
  }));
}

function renderBatchRun(run) {
  currentBatchRun = run;
  elements.batchExportActions.hidden = !run;
  renderBatchRuns();
  if (!run || !Array.isArray(run.items)) {
    elements.batchRunMatrix.replaceChildren(node('div', 'faq-empty-state', 'No batch run selected'));
    return;
  }
  const heading = node('div', 'batch-result-heading');
  heading.append(
    node('h3', '', run.name || 'Question set'),
    node('span', '', `${run.items.length} questions · ${run.created_at || ''}`),
  );
  const tableWrap = node('div', 'batch-table-wrap');
  const table = node('table', 'batch-answer-table');
  const thead = document.createElement('thead');
  const header = document.createElement('tr');
  ['Question', 'Answer', 'Evidence', ''].forEach((label) => header.append(node('th', '', label)));
  thead.append(header);
  const tbody = document.createElement('tbody');
  run.items.forEach((item, index) => {
    const row = document.createElement('tr');
    row.append(node('th', 'batch-question-cell', item.question || `Question ${index + 1}`));

    const answerCell = document.createElement('td');
    const answer = node('p', 'batch-answer-text', item.answer || (item.unanswered ? 'No answer found in this collection.' : 'No answer returned.'));
    answerCell.append(answer);
    row.append(answerCell);

    const evidenceCell = document.createElement('td');
    const sources = Array.isArray(item.sources) ? item.sources : [];
    const status = node('span', item.unanswered ? 'batch-state is-unanswered' : 'batch-state', item.unanswered ? 'Unanswered' : `${formatBatchConfidence(item.confidence)}`);
    evidenceCell.append(status);
    if (sources.length) {
      const evidence = node('div', 'batch-evidence-list');
      evidence.append(...sources.map((source) => batchSourceLink(source, run.collection)));
      evidenceCell.append(evidence);
    }
    row.append(evidenceCell);

    const actionCell = document.createElement('td');
    const rerun = node('button', 'button button-outline batch-rerun-button', batchBusyIndex === index ? 'Rerunning…' : 'Rerun');
    rerun.type = 'button';
    rerun.disabled = batchBusyIndex !== null;
    rerun.addEventListener('click', () => rerunBatchQuestion(index));
    actionCell.append(rerun);
    row.append(actionCell);
    tbody.append(row);
  });
  table.append(thead, tbody);
  tableWrap.append(table);
  elements.batchRunMatrix.replaceChildren(heading, tableWrap);
}

function formatBatchConfidence(confidence) {
  if (typeof confidence === 'number') {
    const percent = confidence <= 1 ? confidence * 100 : confidence;
    return `Confidence ${Math.round(percent)}%`;
  }
  if (typeof confidence === 'string' && confidence) return `Confidence ${confidence}`;
  return 'Evidence-backed';
}

async function loadBatchRun(runId) {
  const run = await request(`/api/batch-answers/${encodeURIComponent(runId)}?collection=${encodeURIComponent(currentCollection)}`);
  renderBatchRun(run);
}

async function refreshBatchRuns() {
  const payload = await request(`/api/batch-answers?collection=${encodeURIComponent(currentCollection)}`);
  batchRuns = payload.runs || [];
  if (currentBatchRun && currentBatchRun.collection !== currentCollection) currentBatchRun = null;
  renderBatchRuns();
  if (currentBatchRun && !batchRuns.some((item) => item.id === currentBatchRun.id)) currentBatchRun = null;
  if (currentBatchRun) {
    const updated = await request(`/api/batch-answers/${encodeURIComponent(currentBatchRun.id)}?collection=${encodeURIComponent(currentCollection)}`);
    renderBatchRun(updated);
  } else if (batchRuns.length) {
    await loadBatchRun(batchRuns[0].id);
  } else {
    renderBatchRun(null);
  }
}

async function rerunBatchQuestion(questionIndex) {
  if (!currentBatchRun) return;
  batchBusyIndex = questionIndex;
  renderBatchRun(currentBatchRun);
  showBatchFeedback('Rerunning this question against the selected collection…');
  try {
    const run = await request(`/api/batch-answers/${encodeURIComponent(currentBatchRun.id)}/questions/${questionIndex}/rerun`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: currentCollection, offline: elements.batchOffline.checked }),
    });
    batchBusyIndex = null;
    renderBatchRun(run);
    showBatchFeedback('Question rerun and saved.');
    await refreshBatchRuns();
  } catch (error) {
    batchBusyIndex = null;
    renderBatchRun(currentBatchRun);
    showBatchFeedback(error.message, 'error');
  }
}

async function downloadBatchExport(format) {
  if (!currentBatchRun) return;
  showBatchFeedback(`Preparing ${format.toUpperCase()} export…`);
  try {
    const response = await fetch(
      `/api/batch-answers/${encodeURIComponent(currentBatchRun.id)}/export?collection=${encodeURIComponent(currentCollection)}&format=${encodeURIComponent(format)}`,
    );
    if (!response.ok) {
      let message = `Export failed (${response.status})`;
      try {
        const payload = await response.json();
        message = payload.detail || message;
      } catch {}
      throw new Error(message);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = node('a');
    link.href = url;
    link.download = `answer-pack.${format === 'markdown' ? 'md' : format}`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    showBatchFeedback(`${format.toUpperCase()} answer pack downloaded.`);
  } catch (error) {
    showBatchFeedback(error.message, 'error');
  }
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
  const previousType = elements.filterType.value;
  const filePlaceholder = node('option', '', 'All files');
  filePlaceholder.value = '';
  elements.filterFile.replaceChildren(filePlaceholder);
  const typeValues = [...new Set(documents.map((document) => {
    if (document.file_type) return String(document.file_type).toLowerCase().replace(/^\./, '');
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
  elements.filterType.value = typeValues.includes(previousType) ? previousType : '';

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
  const importAudio = elements.importKind.value === 'audio';
  const ocr = elements.ocrEnabled.checked;
  setButtonBusy(elements.importButton, true, 'Importing…');
  elements.importProgress.hidden = false;
  elements.importFeedback.hidden = true;
  elements.progressMessage.textContent = importAudio
    ? 'Transcribing the recording locally…'
    : ocr ? 'Reading files and recognizing scanned PDF pages…' : 'Reading files and building the passage index…';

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
        const activity = importAudio ? 'Transcribing audio' : ocr ? 'Importing and recognizing pages' : 'Indexing documents';
        elements.progressMessage.textContent = `${activity}${current}${completed}…`;
      }
    } catch {
      // Keep the import request in control of the visible result.
    }
  }, 900);

  try {
    const result = await request(importAudio ? '/api/audio/import' : '/api/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(importAudio
        ? { path, collection: currentCollection }
        : { path, collection: currentCollection, ocr }),
    });
    finished = true;
    window.clearInterval(progressTimer);
    await refreshStatus();
    await refreshDocuments();
    const feedback = importAudio
      ? `${result.imported ?? result.documents ?? 0} recordings added · ${result.passages ?? 0} transcript passages indexed`
      : `${result.imported ?? result.documents ?? 0} documents added · ${result.passages ?? 0} passages indexed`;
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
    setButtonBusy(elements.importButton, false, importAudio ? 'Import audio' : 'Import files');
  }
});

elements.tableFile.addEventListener('change', () => {
  showTableFeedback('');
});

elements.importKind.addEventListener('change', () => {
  const importAudio = elements.importKind.value === 'audio';
  elements.importTitle.textContent = importAudio ? 'Add a recording' : 'Add documents or a recording';
  elements.importDescription.textContent = importAudio
    ? 'Transcribe a local WAV, MP3, M4A, FLAC, or OGG recording into this collection.'
    : 'Import a folder or a single file. PDFs, Markdown, and text files are supported.';
  elements.folderPathLabel.textContent = importAudio ? 'Audio file path' : 'Folder or file path';
  elements.folderPath.placeholder = importAudio ? '/path/to/recording.wav' : '/path/to/your/documents';
  elements.ocrControls.hidden = importAudio;
  elements.ocrNote.hidden = importAudio;
  elements.importButton.querySelector('span').textContent = importAudio ? 'Import audio' : 'Import files';
});

elements.tableUploadForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = elements.tableFile.files?.[0];
  if (!file) return;
  setButtonBusy(elements.tablePreviewButton, true, 'Importing…');
  elements.tableAnswer.replaceChildren();
  showTableFeedback('');
  try {
    const table = await request(`${tablePath(currentCollection)}?filename=${encodeURIComponent(file.name)}`, {
      method: 'POST',
      body: file,
    });
    elements.tableFile.value = '';
    currentTable = table;
    currentTableId = table.table_id;
    currentTableSheet = table.sheet || null;
    await refreshTableList(table.table_id);
    showTableFeedback(`Imported ${table.filename} into “${currentCollection}”.`);
  } catch (error) {
    showTableFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.tablePreviewButton, false, 'Import table');
  }
});

elements.tableSheet.addEventListener('change', async () => {
  if (!currentTableId) return;
  currentTableOffset = 0;
  try {
    await loadTablePreview(elements.tableSheet.value || undefined);
  } catch (error) {
    showTableFeedback(error.message, 'error');
  }
});

elements.tableCalculateForm.addEventListener('input', updateTablePlan);
elements.tableCalculateForm.addEventListener('change', updateTablePlan);
elements.tableOperation.addEventListener('change', updateTablePlan);

elements.tablePreviousButton.addEventListener('click', async () => {
  currentTableOffset = Math.max(0, currentTableOffset - TABLE_PAGE_SIZE);
  try {
    await loadTableRows();
  } catch (error) {
    showTableFeedback(error.message, 'error');
  }
});

elements.tableNextButton.addEventListener('click', async () => {
  currentTableOffset += TABLE_PAGE_SIZE;
  try {
    await loadTableRows();
  } catch (error) {
    showTableFeedback(error.message, 'error');
  }
});

elements.tableCalculateForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!currentTableId) return;
  const filterColumn = elements.tableFilterColumn.value;
  const filterValue = elements.tableFilterValue.value.trim();
  const filters = filterColumn && filterValue
    ? [{ column: filterColumn, operator: elements.tableFilterOperator.value, value: filterValue }]
    : [];
  setButtonBusy(elements.tableCalculateButton, true, 'Calculating…');
  elements.tableAnswer.replaceChildren(node('div', 'loading-state', 'Calculating from source rows…'));
  try {
    const result = await request('/api/tables/calculate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        table_id: currentTableId,
        sheet: elements.tableSheet.value || null,
        operation: elements.tableOperation.value,
        metric: elements.tableMetric.value || null,
        group_by: elements.tableGroupBy.value || null,
        filters,
      }),
    });
    renderTableAnswer(result);
  } catch (error) {
    elements.tableAnswer.replaceChildren(node('p', 'table-feedback table-feedback-error', error.message));
  } finally {
    setButtonBusy(elements.tableCalculateButton, false, 'Calculate');
  }
});

elements.refreshTablesButton.addEventListener('click', () => {
  refreshTableList().catch((error) => showTableFeedback(error.message, 'error'));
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
  currentAnswerForExport = null;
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

      currentAnswerForExport = {
        question,
        collection: currentCollection,
        answer: answer.answer || '',
        sources,
      };
      const exportRow = node('div', 'answer-export-row');
      const exportButton = node('button', 'button button-outline answer-export-button', 'Export as Markdown');
      exportButton.type = 'button';
      const exportFeedback = node('span', 'answer-export-feedback');
      exportFeedback.setAttribute('role', 'status');
      exportButton.addEventListener('click', async () => {
        if (!currentAnswerForExport || exportButton.disabled) return;
        exportButton.disabled = true;
        exportButton.textContent = 'Exporting…';
        exportFeedback.textContent = '';
        delete exportFeedback.dataset.kind;
        try {
          const response = await fetch('/api/answer-export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(currentAnswerForExport),
          });
          if (!response.ok) {
            const payload = await response.json();
            throw new Error(payload.detail || `Export failed (${response.status})`);
          }
          const blob = await response.blob();
          const downloadUrl = URL.createObjectURL(blob);
          const link = document.createElement('a');
          const disposition = response.headers.get('Content-Disposition') || '';
          const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || 'answer.md';
          link.href = downloadUrl;
          link.download = filename;
          document.body.append(link);
          link.click();
          link.remove();
          window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
          exportFeedback.textContent = 'Markdown note downloaded.';
        } catch (error) {
          exportFeedback.textContent = error.message;
          exportFeedback.dataset.kind = 'error';
        } finally {
          exportButton.disabled = false;
          exportButton.textContent = 'Export as Markdown';
        }
      });
      exportRow.append(exportButton, exportFeedback);
      content.append(exportRow);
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

elements.showWorkspaceView.addEventListener('click', () => setWorkspaceView('workspace'));
elements.showFaqView.addEventListener('click', () => setWorkspaceView('faq'));
elements.showTablesView.addEventListener('click', () => setWorkspaceView('tables'));
elements.showStudyCardsView.addEventListener('click', () => setWorkspaceView('study-cards'));
elements.showBatchAnswersView.addEventListener('click', () => {
  setWorkspaceView('batch');
});

window.addEventListener('collectionchange', () => {
  currentBatchRun = null;
  batchRuns = [];
  currentTable = null;
  currentTableId = null;
  currentTables = [];
  currentTableSheet = null;
  currentTableOffset = 0;
  elements.tableControls.hidden = true;
  elements.tableAnswer.replaceChildren();
  refreshTableList(null).catch((error) => showTableFeedback(error.message, 'error'));
  refreshBatchRuns().catch((error) => showBatchFeedback(error.message, 'error'));
});

elements.batchAnswerForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = elements.batchQuestionSet.files[0];
  if (!file) return;
  setButtonBusy(elements.batchRunButton, true, 'Running…');
  showBatchFeedback('Reading the question set and retrieving evidence…');
  try {
    const questionSet = await file.text();
    const run = await request('/api/batch-answers', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        collection: currentCollection,
        filename: file.name,
        question_set: questionSet,
        offline: elements.batchOffline.checked,
      }),
    });
    elements.batchQuestionSet.value = '';
    currentBatchRun = run;
    showBatchFeedback(`Saved ${run.items.length} answers in “${run.name}”.`);
    await refreshBatchRuns();
  } catch (error) {
    showBatchFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.batchRunButton, false, 'Run question set');
  }
});

elements.batchRefreshRuns.addEventListener('click', () => {
  refreshBatchRuns().catch((error) => showBatchFeedback(error.message, 'error'));
});

elements.batchExportActions.addEventListener('click', (event) => {
  const button = event.target.closest('[data-batch-export]');
  if (button) downloadBatchExport(button.dataset.batchExport);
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
