const elements = {
  connection: document.querySelector('#connection-status'),
  chatPinsHomePanel: document.querySelector('#chat-pins-home'),
  chatPinsHomeList: document.querySelector('#chat-pins-home-list'),
  chatPinsHomeFeedback: document.querySelector('#chat-pins-home-feedback'),
  chatPinsRefreshButton: document.querySelector('#chat-pins-refresh-button'),
  chatPinDetail: document.querySelector('#chat-pin-detail'),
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
  importTarget: document.querySelector('#import-target'),
  folderPath: document.querySelector('#folder-path'),
  folderPathLabel: document.querySelector('#folder-path-label'),
  directorySyncControls: document.querySelector('#directory-sync-controls'),
  directorySyncEnabled: document.querySelector('#directory-sync-enabled'),
  directorySyncNote: document.querySelector('#directory-sync-note'),
  uploadFile: document.querySelector('#upload-file'),
  uploadFileLabel: document.querySelector('#upload-file-label'),
  folderUpload: document.querySelector('#folder-upload'),
  folderUploadLabel: document.querySelector('#folder-upload-label'),
  folderImportPreview: document.querySelector('#folder-import-preview'),
  folderImportSummary: document.querySelector('#folder-import-summary'),
  folderImportFiles: document.querySelector('#folder-import-files'),
  folderImportConfirm: document.querySelector('#folder-import-confirm'),
  folderImportAsk: document.querySelector('#folder-import-ask'),
  ocrControls: document.querySelector('#ocr-controls'),
  ocrEnabled: document.querySelector('#ocr-enabled'),
  ocrNote: document.querySelector('#ocr-note'),
  importButton: document.querySelector('#import-button'),
  importProgress: document.querySelector('#import-progress'),
  progressMessage: document.querySelector('#progress-message'),
  importPageProgress: document.querySelector('#import-page-progress'),
  importFeedback: document.querySelector('#import-feedback'),
  obsidianVaultPath: document.querySelector('#obsidian-vault-path'),
  obsidianPreviewButton: document.querySelector('#obsidian-preview-button'),
  obsidianImportButton: document.querySelector('#obsidian-import-button'),
  obsidianFeedback: document.querySelector('#obsidian-feedback'),
  obsidianImportErrors: document.querySelector('#obsidian-import-errors'),
  obsidianPreview: document.querySelector('#obsidian-preview'),
  pdfImportPreview: document.querySelector('#pdf-import-preview'),
  pdfPreviewDocument: document.querySelector('#pdf-preview-document'),
  pdfPreviewPage: document.querySelector('#pdf-preview-page'),
  pdfPreviewOriginal: document.querySelector('#pdf-preview-original'),
  pdfPreviewImage: document.querySelector('#pdf-preview-image'),
  pdfPreviewText: document.querySelector('#pdf-preview-text'),
  documentList: document.querySelector('#document-list'),
  batchDocumentTags: document.querySelector('#batch-document-tags'),
  applyBatchDocumentTags: document.querySelector('#apply-batch-document-tags'),
  selectedDocumentCount: document.querySelector('#selected-document-count'),
  documentCatalogSearch: document.querySelector('#document-catalog-search'),
  documentCatalogCount: document.querySelector('#document-catalog-count'),
  exportDocumentCatalogButton: document.querySelector('#export-document-catalog-button'),
  offlineBundlePreviewButton: document.querySelector('#offline-bundle-preview-button'),
  offlineBundleExportButton: document.querySelector('#offline-bundle-export-button'),
  offlineBundleEntrypointLink: document.querySelector('#offline-bundle-entrypoint-link'),
  offlineBundleArchiveLink: document.querySelector('#offline-bundle-archive-link'),
  offlineBundleFeedback: document.querySelector('#offline-bundle-feedback'),
  offlineBundlePreview: document.querySelector('#offline-bundle-preview'),
  knowledgeArchiveExportButton: document.querySelector('#knowledge-archive-export-button'),
  knowledgeArchiveSelectButton: document.querySelector('#knowledge-archive-select-button'),
  knowledgeArchiveFile: document.querySelector('#knowledge-archive-file'),
  knowledgeArchiveImportButton: document.querySelector('#knowledge-archive-import-button'),
  knowledgeArchiveFeedback: document.querySelector('#knowledge-archive-feedback'),
  knowledgeArchiveTarget: document.querySelector('#knowledge-archive-target'),
  sourceCollectionExportButton: document.querySelector('#source-collection-export-button'),
  sourceCollectionSelectButton: document.querySelector('#source-collection-select-button'),
  sourceCollectionTransferFile: document.querySelector('#source-collection-transfer-file'),
  sourceCollectionImportButton: document.querySelector('#source-collection-import-button'),
  sourceCollectionSelectionCount: document.querySelector('#source-collection-selection-count'),
  sourceCollectionTransferFeedback: document.querySelector('#source-collection-transfer-feedback'),
  sourceCollectionTransferDocuments: document.querySelector('#source-collection-transfer-documents'),
  sourceCollectionTransferTarget: document.querySelector('#source-collection-transfer-target'),
  refreshDocumentsButton: document.querySelector('#refresh-documents-button'),
  openVersionCompareButton: document.querySelector('#open-version-compare-button'),
  versionComparePicker: document.querySelector('#version-compare-picker'),
  versionOldSelection: document.querySelector('#version-old-selection'),
  versionNewSelection: document.querySelector('#version-new-selection'),
  versionCompareSubmit: document.querySelector('#version-compare-submit'),
  versionCompareClear: document.querySelector('#version-compare-clear'),
  versionCompareCancel: document.querySelector('#version-compare-cancel'),
  versionComparisonPanel: document.querySelector('#version-comparison'),
  versionComparisonDocuments: document.querySelector('#version-comparison-documents'),
  versionComparisonSummary: document.querySelector('#version-comparison-summary'),
  versionOnlyChanges: document.querySelector('#version-only-changes'),
  versionDownloadMarkdown: document.querySelector('#version-download-markdown'),
  versionComparisonBack: document.querySelector('#version-comparison-back'),
  versionSectionToc: document.querySelector('#version-section-toc'),
  versionSectionList: document.querySelector('#version-section-list'),
  searchForm: document.querySelector('#search-form'),
  searchCollectionSelect: document.querySelector('#search-collection-select'),
  searchCollectionHint: document.querySelector('#search-collection-hint'),
  searchQuery: document.querySelector('#search-query'),
  searchButton: document.querySelector('#search-button'),
  searchSourceFilter: document.querySelector('#search-source-filter'),
  searchSourceOptions: document.querySelector('#search-source-options'),
  searchResultCount: document.querySelector('#search-result-count'),
  searchExportButton: document.querySelector('#search-export-button'),
  searchExportStatus: document.querySelector('#search-export-status'),
  searchScope: document.querySelector('#search-scope'),
  searchResults: document.querySelector('#search-results'),
  askForm: document.querySelector('#ask-form'),
  question: document.querySelector('#question'),
  filterFile: document.querySelector('#filter-file'),
  filterType: document.querySelector('#filter-type'),
  filterAfter: document.querySelector('#filter-after'),
  filterBefore: document.querySelector('#filter-before'),
  filterDocumentTags: document.querySelector('#filter-document-tags'),
  askButton: document.querySelector('#ask-button'),
  answerArea: document.querySelector('#answer-area'),
  newConversationButton: document.querySelector('#new-conversation-button'),
  conversationStatus: document.querySelector('#conversation-status'),
  conversationContext: document.querySelector('#conversation-context'),
  conversationHint: document.querySelector('#conversation-hint'),
  conversationHistory: document.querySelector('#conversation-history'),
  conversationHistorySummary: document.querySelector('#conversation-history-summary'),
  conversationTurns: document.querySelector('#conversation-turns'),
  knowledgeBaseCompareEnabled: document.querySelector('#knowledge-base-compare-enabled'),
  knowledgeBaseComparePicker: document.querySelector('#knowledge-base-compare-picker'),
  knowledgeBaseCompareOptions: document.querySelector('#knowledge-base-compare-options'),
  questionSourceFilters: document.querySelector('#question-source-filters'),
  askEvidenceFilters: document.querySelector('#ask-evidence-filters'),
  showKnowledgeBaseCompareView: document.querySelector('#show-knowledge-base-compare-view'),
  compareForm: document.querySelector('#compare-form'),
  openSourceCompareButton: document.querySelector('#open-source-compare-button'),
  compareSourcePicker: document.querySelector('#compare-source-picker'),
  compareQuestion: document.querySelector('#compare-question'),
  compareDimensions: document.querySelector('#compare-dimensions'),
  addCompareDimension: document.querySelector('#add-compare-dimension'),
  compareSynthesize: document.querySelector('#compare-synthesize'),
  compareButton: document.querySelector('#compare-button'),
  compareFeedback: document.querySelector('#compare-feedback'),
  refreshComparisonMatrices: document.querySelector('#refresh-comparison-matrices'),
  comparisonMatrixList: document.querySelector('#comparison-matrix-list'),
  comparisonResult: document.querySelector('#comparison-result'),
  compareMode: document.querySelector('#compare-mode'),
  compareNotice: document.querySelector('#compare-notice'),
  sourceComparisonTable: document.querySelector('#source-comparison-table'),
  downloadComparisonMarkdown: document.querySelector('#download-comparison-markdown'),
  downloadComparisonCsv: document.querySelector('#download-comparison-csv'),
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
  showFaqBooksView: document.querySelector('#show-faq-books-view'),
  showGlossariesView: document.querySelector('#show-glossaries-view'),
  showAnnotationsView: document.querySelector('#show-annotations-view'),
  annotationsPanel: document.querySelector('#annotation-browser'),
  showAnswerBookmarksView: document.querySelector('#show-answer-bookmarks-view'),
  answerBookmarksPanel: document.querySelector('#answer-bookmarks-view'),
  showAnswerNotesView: document.querySelector('#show-answer-notes-view'),
  answerNotesPanel: document.querySelector('#answer-notes-view'),
  showStudyCardsView: document.querySelector('#show-study-cards-view'),
  tablesPanel: document.querySelector('#tables-view'),
  glossariesPanel: document.querySelector('#glossaries-view'),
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

let currentCollection = new URLSearchParams(window.location.search).get('collection')
  || localStorage.getItem('local-rag-current-collection') || 'default';
let collectionRevision = 0;
let statusRequestVersion = 0;
let documentRequestVersion = 0;
let searchRequestVersion = 0;
let searchSourceScope = null;
let searchExportRequestVersion = 0;
let searchExportController = null;
let searchExportBusy = false;
let askRequestVersion = 0;
let availableCollections = [];
let selectedKnowledgeBases = new Set();
let currentComparisonMatrix = null;
let currentAnswerForExport = null;
let pendingAnswerSnapshot = null;
let answerSourceTargetSequence = 0;
let chatPins = [];
let chatPinsRequestVersion = 0;
let chatPinsCollection = null;
let chatPinsLoaded = false;
const inlineAskParameters = new URLSearchParams(window.location.search);
let inlineSelection = (() => {
  const token = inlineAskParameters.get('inline_ask') || '';
  let handoff = null;
  if (/^[\w-]{20,80}$/.test(token)) {
    try {
      const key = `inline-ask:${token}`;
      handoff = JSON.parse(sessionStorage.getItem(key) || 'null');
      sessionStorage.removeItem(key);
    } catch { /* Ignore an expired or invalid handoff token. */ }
  }
  const text = typeof handoff?.text === 'string' ? handoff.text : '';
  const passageId = Number(handoff?.passage_id);
  const startOffset = Number(handoff?.start_offset);
  const endOffset = Number(handoff?.end_offset);
  const hadHandoff = inlineAskParameters.has('inline_ask');
  inlineAskParameters.delete('inline_ask');
  const query = inlineAskParameters.toString();
  if (hadHandoff) {
    window.history.replaceState(
      null,
      '',
      `${window.location.pathname}${query ? `?${query}` : ''}${window.location.hash}`,
    );
  }
  return text && Number.isInteger(passageId) && passageId > 0
    ? {
      text,
      passage_id: passageId,
      ...(Number.isInteger(startOffset) && startOffset >= 0 && Number.isInteger(endOffset) && endOffset > startOffset
        ? { start_offset: startOffset, end_offset: endOffset }
        : {}),
    }
    : null;
})();
const conversationContextLimit = 8;
let conversationTurns = [];
let conversationBusy = false;
let conversationNotice = '';
let conversationScopeKey = null;
let comparisonBusy = false;
let comparisonMatrixOpenRequest = 0;
let comparisonMatrixListRequest = 0;
let currentTableId = null;
let currentTable = null;
let currentTables = [];
let currentTableSheet = null;
let currentTableOffset = 0;
let currentBatchRun = null;
let batchRuns = [];
let batchBusyIndex = null;
let versionCompareMode = false;
let versionOldDocumentId = null;
let versionNewDocumentId = null;
let versionComparisonBusy = false;
let loadedDocuments = [];
let knowledgeArchiveExportBusy = false;
let knowledgeArchiveImportBusy = false;
let sourceCollectionExportBusy = false;
let sourceCollectionImportBusy = false;
const selectedDocumentIdsForTags = new Set();
let currentVersionComparison = null;
let currentVersionComparisonMarkdown = '';
let pdfPreviewCollection = currentCollection;
let pdfPreviewRequestVersion = 0;
let obsidianPreviewState = null;
let obsidianRequestVersion = 0;
let folderImportPreviewState = null;
let folderImportRequestVersion = 0;
let folderImportScanVersion = null;
let folderImportBusy = false;

const TABLE_PAGE_SIZE = 50;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function normalizeCitationSources(sources) {
  const items = Array.isArray(sources) ? sources : [];
  const reserved = new Set();
  items.forEach((source) => {
    const number = source?.citation_number;
    if (Number.isInteger(number) && number > 0) reserved.add(number);
  });
  const used = new Set();
  return items.map((source, index) => {
    const validNumber = Number.isInteger(source?.citation_number) && source.citation_number > 0;
    let citationNumber = validNumber && !used.has(source.citation_number) ? source.citation_number : null;
    if (citationNumber === null) {
      citationNumber = index + 1;
      while (reserved.has(citationNumber) || used.has(citationNumber)) citationNumber += 1;
    }
    used.add(citationNumber);
    return { ...source, citation_number: citationNumber };
  });
}

function citationTargetIds(sources) {
  const prefix = `answer-source-target-${++answerSourceTargetSequence}`;
  return new Map(sources.map((source, index) => [source.citation_number, `${prefix}-${index + 1}`]));
}

function renderAnswerWithCitations(answer, sources, targets, onCitationClick) {
  const paragraph = node('p', 'answer-text');
  const text = String(answer || '没有返回答案。');
  const sourceByNumber = new Map(sources.map((source) => [source.citation_number, source]));
  const citationPattern = /\[(\d+)\]/g;
  let lastIndex = 0;
  let match;
  while ((match = citationPattern.exec(text))) {
    paragraph.append(document.createTextNode(text.slice(lastIndex, match.index)));
    const citationNumber = Number(match[1]);
    const source = sourceByNumber.get(citationNumber);
    const targetId = targets.get(citationNumber);
    if (!source || !targetId) {
      paragraph.append(document.createTextNode(match[0]));
    } else {
      const title = source.title || source.document || '原文片段';
      const link = node('a', 'answer-citation-link', match[0]);
      link.href = `#${targetId}`;
      link.setAttribute('aria-label', `跳转到引用 [${citationNumber}]：${title}`);
      link.addEventListener('click', (event) => {
        event.preventDefault();
        onCitationClick(targetId);
      });
      paragraph.append(link);
    }
    lastIndex = citationPattern.lastIndex;
  }
  paragraph.append(document.createTextNode(text.slice(lastIndex)));
  return paragraph;
}

function focusCitationTarget(targetId) {
  const target = document.getElementById(targetId);
  if (!target) return;
  target.hidden = false;
  target.scrollIntoView({ behavior: 'smooth', block: 'center' });
  target.focus({ preventScroll: true });
}

async function request(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.detail || payload.error || `请求失败（${response.status}）`);
  }
  return payload;
}

function setButtonBusy(button, busy, label) {
  button.disabled = busy;
  const text = button.querySelector('span') || button;
  if (label) text.textContent = label;
}

const folderImportSupportedSuffixes = new Set(['.pdf', '.md', '.markdown', '.txt']);

function folderImportStatusLabel(status) {
  return ({
    new: '待导入',
    update: '待更新',
    unchanged: '将跳过',
    added: '已新增',
    updated: '已更新',
    deleted: '已删除',
    unsupported: '不支持',
    failed: '失败',
    success: '已索引',
    skipped: '已跳过',
  })[status] || status || '待导入';
}

function folderImportSize(size) {
  if (!Number.isFinite(size) || size < 0) return '—';
  if (size < 1024) return `${size} B`;
  const units = ['KB', 'MB', 'GB'];
  let value = size / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unit]}`;
}

function renderFolderImportPreview(preview) {
  const files = preview.files || [];
  const pending = preview.completed ? 0 : files.filter((file) => ['new', 'update', 'deleted'].includes(file.status)).length;
  const skipped = files.filter((file) => file.status === 'unchanged' || file.status === 'unsupported').length;
  const failed = files.filter((file) => file.status === 'failed').length;
  const unsupported = files.filter((file) => file.status === 'unsupported').length;
  const summary = preview.sync
    ? `${preview.folder_name || '所选文件夹'} · ${preview.total ?? files.length} 个文件 · 新增 ${preview.added ?? files.filter((file) => file.status === 'new').length} 个 · 更新 ${preview.updated ?? files.filter((file) => file.status === 'update').length} 个 · 删除 ${preview.deleted ?? files.filter((file) => file.status === 'deleted').length} 个 · 未变 ${preview.unchanged ?? files.filter((file) => file.status === 'unchanged').length} 个${unsupported ? ` · 不支持 ${unsupported} 个` : ''}${failed ? ` · ${failed} 个扫描失败` : ''}`
    : `${preview.folder_name || '所选文件夹'} · ${files.length} 个文件 · ${preview.supported ?? files.filter((file) => folderImportSupportedSuffixes.has(file.suffix)).length} 个支持格式 · ${pending} 个待导入 · ${skipped} 个将跳过${failed ? ` · ${failed} 个扫描失败` : ''}`;
  elements.folderImportSummary.textContent = preview.summary || summary;
  elements.folderImportFiles.replaceChildren();
  if (!files.length) {
    const row = node('tr', 'folder-import-empty');
    const cell = node('td', '', preview.emptyMessage || '文件夹中没有可显示的文件。');
    cell.colSpan = 5;
    row.append(cell);
    elements.folderImportFiles.append(row);
  } else {
    for (const file of files) {
      const row = node('tr', '');
      const status = node('span', `folder-import-status is-${file.status || 'new'}`, folderImportStatusLabel(file.status));
      row.append(
        node('td', 'folder-import-path', file.relative_path || file.path || file.name || ''),
        node('td', '', (file.file_type || file.suffix || '—').replace(/^\./, '').toUpperCase()),
        node('td', '', folderImportSize(Number(file.size))),
      );
      const statusCell = node('td', '');
      statusCell.append(status);
      row.append(statusCell, node('td', '', file.reason || ''));
      elements.folderImportFiles.append(row);
    }
  }
  elements.folderImportPreview.hidden = false;
  const confirmLabel = preview.sync ? '确认并同步' : '确认并建立索引';
  elements.folderImportConfirm.textContent = folderImportBusy
    ? (preview.sync ? '正在同步…' : '正在建立索引…')
    : confirmLabel;
  elements.folderImportConfirm.disabled = folderImportBusy || pending === 0;
}

function updateDirectorySyncControls() {
  const visible = elements.importKind.value === 'folder' && !elements.folderUpload.files?.length;
  elements.directorySyncControls.hidden = !visible;
  elements.directorySyncNote.hidden = !visible;
}

function invalidateFolderImportPreview() {
  folderImportRequestVersion += 1;
  if (folderImportScanVersion !== null) {
    folderImportScanVersion = null;
    const importKind = elements.importKind.value;
    setButtonBusy(elements.importButton, false, importKind === 'audio' ? '导入录音' : importKind === 'folder' ? '扫描文件夹' : '导入文件');
  }
  folderImportPreviewState = null;
  elements.folderImportPreview.hidden = true;
  elements.folderImportFiles.replaceChildren();
  elements.folderImportSummary.textContent = '';
  setButtonBusy(elements.folderImportConfirm, true, '确认并建立索引');
  elements.folderImportAsk.hidden = true;
}

async function previewServerFolder(path) {
  invalidateFolderImportPreview();
  const version = folderImportRequestVersion;
  folderImportScanVersion = version;
  const collection = currentCollection;
  const ocr = elements.ocrEnabled.checked;
  const sync = elements.directorySyncEnabled.checked;
  elements.folderImportPreview.hidden = false;
  delete elements.folderImportSummary.dataset.kind;
  elements.folderImportSummary.textContent = '正在扫描文件夹…';
  setButtonBusy(elements.importButton, true, '正在扫描…');
  try {
    const preview = await request('/api/folder-import/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, collection, ocr, sync }),
    });
    if (version !== folderImportRequestVersion || collection !== currentCollection) return;
    const currentPreview = { ...preview, sync };
    folderImportPreviewState = { source: 'server', collection, path: preview.path || path, ocr, sync, preview: currentPreview };
    renderFolderImportPreview(currentPreview);
  } catch (error) {
    if (version !== folderImportRequestVersion) return;
    renderFolderImportPreview({ files: [], folder_name: path, summary: error.message, emptyMessage: '扫描未完成。' });
    elements.folderImportSummary.dataset.kind = 'error';
  } finally {
    if (folderImportScanVersion === version) {
      folderImportScanVersion = null;
      setButtonBusy(elements.importButton, false, '扫描文件夹');
    }
    if (version === folderImportRequestVersion) {
      if (folderImportPreviewState) renderFolderImportPreview(folderImportPreviewState.preview);
    }
  }
}

function previewBrowserFolder(fileList) {
  invalidateFolderImportPreview();
  const files = [...fileList];
  if (!files.length) return;
  const firstPath = files[0].webkitRelativePath || files[0].name;
  const folderName = firstPath.split('/')[0] || '本地文件夹';
  const rows = files.map((file) => {
    const browserPath = file.webkitRelativePath || `${folderName}/${file.name}`;
    const parts = browserPath.split('/');
    const relativePath = parts.length > 1 && parts[0] === folderName
      ? parts.slice(1).join('/')
      : browserPath;
    const suffix = `.${file.name.split('.').pop().toLowerCase()}`;
    const supported = folderImportSupportedSuffixes.has(suffix);
    return {
      name: file.name,
      path: relativePath,
      relative_path: relativePath,
      suffix: file.name.includes('.') ? suffix : '',
      file_type: file.name.includes('.') ? suffix.slice(1) : '',
      size: file.size,
      status: supported ? 'new' : 'unsupported',
      reason: supported ? '待导入' : '不支持的文件格式',
      file,
    };
  }).sort((left, right) => left.relative_path.localeCompare(right.relative_path, 'zh-CN'));
  const supported = rows.filter((file) => file.status === 'new').length;
  const preview = {
    sync: false,
    folder_name: folderName,
    files: rows,
    total: rows.length,
    supported,
    skipped: rows.length - supported,
    failed: 0,
    pending: supported,
  };
  folderImportPreviewState = {
    source: 'browser',
    collection: currentCollection,
    folderName,
    ocr: elements.ocrEnabled.checked,
    sync: false,
    files: rows,
    preview,
  };
  delete elements.folderImportSummary.dataset.kind;
  renderFolderImportPreview(preview);
}

async function importFolderPreview() {
  const state = folderImportPreviewState;
  if (!state || state.collection !== currentCollection || folderImportBusy) return;
  folderImportBusy = true;
  const version = folderImportRequestVersion;
  const filesToImport = state.preview.files.filter((file) => file.status !== 'failed');
  const syncing = state.source === 'server' && state.sync;
  const progressMessage = syncing ? '正在同步文件夹…' : '正在为文件建立索引…';
  elements.importProgress.hidden = false;
  elements.importPageProgress.hidden = true;
  elements.importPageProgress.value = 0;
  elements.progressMessage.textContent = progressMessage;
  elements.importFeedback.hidden = true;
  elements.folderImportAsk.hidden = true;
  setButtonBusy(elements.folderImportConfirm, true, syncing ? '正在同步…' : '正在建立索引…');
  elements.importKind.disabled = true;
  elements.folderPath.disabled = true;
  elements.folderUpload.disabled = true;
  elements.ocrEnabled.disabled = true;
  elements.directorySyncEnabled.disabled = true;
  elements.importButton.disabled = true;

  let finished = false;
  const progressTimer = window.setInterval(async () => {
    if (finished || version !== folderImportRequestVersion) return;
    try {
      const status = await refreshStatus();
      const progress = status.progress;
      if (progress && typeof progress === 'object' && progress.active) {
        const current = progress.current ? ` · ${progress.current}` : '';
        const completed = progress.total ? ` (${progress.completed || 0}/${progress.total})` : '';
        const activity = syncing ? '正在同步文件夹' : '正在为文件建立索引';
        elements.progressMessage.textContent = `${activity}${current}${completed}…`;
        if (progress.page_total) {
          elements.importPageProgress.max = progress.page_total;
          elements.importPageProgress.value = progress.page;
          elements.importPageProgress.hidden = false;
        }
      }
    } catch {
      // Keep the import request in control of the visible result.
    }
  }, 900);

  try {
    let result;
    if (state.source === 'server' && state.sync) {
      result = await request('/api/directory-sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          path: state.path,
          collection: state.collection,
          ocr: state.ocr,
        }),
      });
    } else if (state.source === 'server') {
      result = await request('/api/folder-import/import', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          path: state.path,
          collection: state.collection,
          ocr: state.ocr,
          files: filesToImport.map((file) => file.relative_path || file.path),
        }),
      });
    } else {
      const data = new FormData();
      data.set('collection', state.collection);
      data.set('folder_name', state.folderName);
      data.set('ocr', String(state.ocr));
      for (const file of state.files) {
        if (file.status === 'new') data.append('files', file.file, file.file.webkitRelativePath || `${state.folderName}/${file.file.name}`);
      }
      result = await request('/api/folder-import/upload', { method: 'POST', body: data });
    }
    finished = true;
    window.clearInterval(progressTimer);
    if (version !== folderImportRequestVersion || state.collection !== currentCollection) return;
    await refreshStatus();
    await refreshDocuments();
    if (version !== folderImportRequestVersion || state.collection !== currentCollection) return;
    showPdfImportPreview(result.preview_documents, result.collection || state.collection);
    const resultsByPath = new Map((result.results || []).map((item) => [item.path, item]));
    const completedFiles = state.source === 'server' && state.preview.sync
      ? (result.results || []).map((item) => {
        const original = state.preview.files.find((file) => (file.relative_path || file.path) === item.path);
        const suffix = item.path.includes('.') ? `.${item.path.split('.').pop().toLowerCase()}` : '';
        return {
          ...(original || {
            path: item.path,
            relative_path: item.path,
            suffix,
            file_type: suffix.slice(1),
            size: 0,
          }),
          ...item,
          relative_path: item.path,
        };
      })
      : state.preview.files.map((file) => {
        if (file.status === 'unsupported') return { ...file, status: 'skipped', reason: '不支持的文件格式' };
        if (file.status === 'failed') return file;
        const item = resultsByPath.get(file.relative_path || file.path);
        return item ? { ...file, status: item.status, reason: item.reason || '' } : file;
      });
    const counts = state.source === 'server' && result.sync
      ? {
        success: result.imported || 0,
        skipped: result.skipped || 0,
        failed: result.failed || 0,
        added: result.added || 0,
        updated: result.updated || 0,
        deleted: result.deleted || 0,
        unchanged: result.unchanged || 0,
      }
      : {
        success: completedFiles.filter((file) => file.status === 'success').length,
        skipped: completedFiles.filter((file) => file.status === 'skipped').length,
        failed: completedFiles.filter((file) => file.status === 'failed').length,
      };
    const summary = `导入完成 · 成功 ${counts.success} 个 · 跳过 ${counts.skipped} 个 · 失败 ${counts.failed} 个${result.sync ? ` · 新增 ${counts.added} 个 · 更新 ${counts.updated} 个 · 删除 ${counts.deleted} 个 · 未变 ${counts.unchanged} 个` : ''}`;
    const preview = {
      ...state.preview,
      files: completedFiles,
      completed: true,
      pending: 0,
      skipped: counts.skipped,
      failed: counts.failed,
      ...(result.sync ? {
        added: counts.added,
        updated: counts.updated,
        deleted: counts.deleted,
        unchanged: counts.unchanged,
      } : {}),
      summary,
    };
    state.preview = preview;
    state.files = completedFiles;
    state.imported = true;
    renderFolderImportPreview(preview);
    elements.folderImportAsk.hidden = result.sync ? result.documents <= 0 : counts.success === 0;
    elements.importFeedback.textContent = result.sync
      ? `同步完成：新增 ${counts.added} 个、更新 ${counts.updated} 个、删除 ${counts.deleted} 个、未变 ${counts.unchanged} 个，失败 ${counts.failed} 个。`
      : `已导入 ${counts.success} 个文件，跳过 ${counts.skipped} 个，失败 ${counts.failed} 个。`;
    elements.importFeedback.dataset.kind = counts.failed ? 'error' : 'success';
    elements.importFeedback.hidden = false;
  } catch (error) {
    finished = true;
    window.clearInterval(progressTimer);
    if (version !== folderImportRequestVersion) return;
    elements.importFeedback.textContent = error.message;
    elements.importFeedback.dataset.kind = 'error';
    elements.importFeedback.hidden = false;
  } finally {
    folderImportBusy = false;
    finished = true;
    window.clearInterval(progressTimer);
    elements.importProgress.hidden = true;
    elements.importPageProgress.hidden = true;
    elements.importKind.disabled = false;
    elements.folderPath.disabled = false;
    elements.folderUpload.disabled = false;
    elements.ocrEnabled.disabled = false;
    elements.directorySyncEnabled.disabled = false;
    elements.importButton.disabled = false;
    if (version === folderImportRequestVersion) {
      setButtonBusy(elements.folderImportConfirm, false, '确认并建立索引');
      renderFolderImportPreview(folderImportPreviewState?.preview || { files: [] });
    }
  }
}

function askButtonLabel() {
  if (inlineSelection) return '针对选中内容提问';
  if (elements.knowledgeBaseCompareEnabled.checked) return '比较回答';
  return conversationTurns.length ? '继续追问' : '提问';
}

function renderAnswerPlaceholder() {
  const placeholder = node('div', 'answer-placeholder');
  const spark = node('span', 'answer-spark', '✳');
  spark.setAttribute('aria-hidden', 'true');
  placeholder.append(spark, node('p', '', '答案会显示在这里，并附上来源原文片段的链接。'));
  elements.answerArea.replaceChildren(placeholder);
}

function questionScopeKey() {
  const filters = answerFilters();
  return JSON.stringify({
    ...filters,
    document_tags: filters.document_tags.sort(),
    document_ids: window.questionSourceFilters.documentIds()?.sort((a, b) => a - b) ?? null,
  });
}

function renderConversation() {
  const comparing = elements.knowledgeBaseCompareEnabled.checked;
  const count = conversationTurns.length;
  const status = comparing ? '多知识库比较' : count ? `当前会话 · ${count} 轮问答` : '新会话';
  elements.conversationStatus.textContent = `${status}${conversationBusy ? (comparing ? ' · 正在比较…' : ' · 正在回答…') : ''}`;
  elements.conversationStatus.dataset.state = conversationBusy ? 'busy' : count ? 'active' : 'new';
  const documentIds = window.questionSourceFilters.documentIds();
  elements.conversationContext.textContent = comparing
    ? '各知识库分别回答同一个问题。'
    : `${currentCollection} · ${inlineSelection ? '围绕选中的原文' : documentIds === null ? '整个知识库' : `仅所选 ${documentIds.length} 份资料`}`;
  const contextTurns = conversationTurns.slice(-conversationContextLimit);
  const contextTruncated = contextTurns.some((turn) => [...turn.question].length > 2000 || [...turn.answer].length > 20000);
  const contextHint = comparing
    ? '每次比较独立提问。关闭比较后可开始普通问答会话。'
    : `可直接继续追问；接下来的问题会结合最近 ${conversationContextLimit} 轮问答。刷新页面或新建会话后清空。${contextTruncated ? '较长问答用于追问时会截断至问题 2000 字、答案 20000 字，完整内容仍可在会话记录中查看。' : ''}`;
  elements.conversationHint.textContent = [conversationNotice, contextHint].filter(Boolean).join(' ');
  elements.question.placeholder = count ? '继续追问，例如：它的具体要求是什么？' : '你想了解什么？';
  elements.conversationHistory.hidden = !count;
  elements.conversationHistorySummary.textContent = `查看本次会话 · ${count} 轮问答`;
  elements.conversationTurns.replaceChildren(...conversationTurns.map((turn, index) => {
    const item = node('li', 'conversation-turn');
    item.append(
      node('span', 'conversation-turn-number', `第 ${index + 1} 轮`),
      node('strong', 'conversation-question', turn.question),
      node('p', 'conversation-answer', turn.answer),
    );
    if (turn.sources.length) {
      const sources = node('ul', 'conversation-sources');
      turn.sources.forEach((source, sourceIndex) => {
        const entry = node('li');
        const link = node('a', 'conversation-source-link', `[${sourceIndex + 1}] ${source.title || source.document || '原文片段'} · ${formatLocation(source.location)}`);
        link.href = window.localRagSourceUrl(source, turn.collection);
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        entry.append(link);
        sources.append(entry);
      });
      item.append(sources);
    }
    return item;
  }));
}

function resetConversation({ clearQuestion = true, clearSelection = true, preserveAnswer = false, notice = '', focus = false } = {}) {
  askRequestVersion += 1;
  conversationTurns = [];
  conversationBusy = false;
  conversationNotice = notice;
  if (preserveAnswer && pendingAnswerSnapshot) {
    elements.answerArea.replaceChildren(...pendingAnswerSnapshot.nodes);
    currentAnswerForExport = pendingAnswerSnapshot.answer;
  } else if (!preserveAnswer) {
    currentAnswerForExport = null;
    renderAnswerPlaceholder();
  }
  pendingAnswerSnapshot = null;
  if (clearQuestion) elements.question.value = '';
  if (clearSelection) removeInlineSelection();
  conversationScopeKey = questionScopeKey();
  elements.conversationHistory.open = false;
  renderConversation();
  setButtonBusy(elements.askButton, false, askButtonLabel());
  if (focus) elements.question.focus({ preventScroll: true });
}

function resetConversationForScope() {
  const scope = questionScopeKey();
  if (!elements.knowledgeBaseCompareEnabled.checked && conversationScopeKey !== null && scope !== conversationScopeKey) {
    resetConversation({
      clearQuestion: false,
      preserveAnswer: true,
      notice: '提问范围已更改，后续提问将使用新范围；已生成的答案及引用保持不变。',
    });
    return;
  }
  conversationScopeKey = scope;
  renderConversation();
}

function removeInlineSelection() {
  inlineSelection = null;
  const url = new URL(window.location.href);
  for (const key of ['inline_ask', 'selected_text', 'selected_passage_id', 'source_url']) {
    url.searchParams.delete(key);
  }
  window.history.replaceState(null, '', url);
  renderInlineSelection();
}

function clearInlineSelection() {
  resetConversation({ clearQuestion: false, notice: '已清除选段，已开始新会话。' });
}

function renderInlineSelection() {
  const existing = document.querySelector('#inline-ask-selection');
  if (!inlineSelection) {
    existing?.remove();
    if (!elements.askButton.disabled) setButtonBusy(elements.askButton, false, askButtonLabel());
    return;
  }
  const panel = existing || node('section', 'inline-ask-selection');
  panel.id = 'inline-ask-selection';
  panel.setAttribute('aria-label', '本次提问选中的原文');
  panel.replaceChildren(
    node('strong', '', '本次提问将围绕这段原文'),
    node('blockquote', 'inline-ask-quote', inlineSelection.text),
  );
  const clear = node('button', 'button button-outline inline-ask-clear', '清除选段');
  clear.type = 'button';
  clear.addEventListener('click', clearInlineSelection);
  panel.append(clear);
  elements.askForm.prepend(panel);
  if (!elements.askButton.disabled) setButtonBusy(elements.askButton, false, askButtonLabel());
}

function renderAnswerSelection(selection) {
  if (!selection?.text) return null;
  const panel = node('section', 'answer-selection');
  panel.setAttribute('aria-label', '本次提问选中的原文');
  panel.append(
    node('h3', 'answer-selection-title', '本次问题选中的原文'),
    node('blockquote', 'answer-selection-quote', selection.text),
  );
  if (typeof selection.source_url === 'string' && selection.source_url.startsWith('/source/')) {
    const link = node('a', 'answer-selection-back', '返回原文选区继续阅读');
    link.href = selection.source_url;
    panel.append(link);
  }
  return panel;
}

function formatLocation(location) {
  if (!location) return '原文片段';
  if (typeof location === 'string') return location;
  if (location.page !== undefined) return `第 ${location.page} 页`;
  if (location.heading) return location.heading;
  if (location.section) return location.section;
  return location.label || '原文片段';
}

function sourcePreviewCitationText(text, source, location, collection) {
  const title = source.title || source.document || '未命名文档';
  const sourceUrl = typeof window.localRagSourceUrl === 'function'
    ? window.localRagSourceUrl(source, collection)
    : source.url || '';
  return [
    text,
    '',
    `来源：${title}`,
    `位置：${formatLocation(location)}`,
    `来源链接：${sourceUrl}`,
  ].join('\n');
}

function renderKnowledgeBaseOptions() {
  selectedKnowledgeBases = new Set(
    [...selectedKnowledgeBases].filter((name) => availableCollections.some((item) => item.name === name)),
  );
  if (!selectedKnowledgeBases.size) selectedKnowledgeBases.add(currentCollection);
  elements.knowledgeBaseCompareOptions.replaceChildren(...availableCollections.map((collection) => {
    const label = node('label', 'knowledge-base-compare-option');
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.name = 'compare-collection';
    checkbox.value = collection.name;
    checkbox.checked = selectedKnowledgeBases.has(collection.name);
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) selectedKnowledgeBases.add(collection.name);
      else selectedKnowledgeBases.delete(collection.name);
    });
    label.append(checkbox, node('span', '', collection.name));
    return label;
  }));
}

function updateKnowledgeBaseCompareMode() {
  const enabled = elements.knowledgeBaseCompareEnabled.checked;
  const wasEnabled = !elements.knowledgeBaseComparePicker.hidden;
  elements.knowledgeBaseComparePicker.hidden = !enabled;
  elements.askEvidenceFilters.hidden = enabled;
  if (enabled === wasEnabled) return;
  resetConversation({ clearQuestion: false });
}

function renderKnowledgeBaseComparison(comparison) {
  const cards = node('div', 'knowledge-base-comparison');
  comparison.results.forEach((answer) => {
    const card = node('article', 'knowledge-base-answer-card');
    card.dataset.collection = answer.collection;
    card.setAttribute('aria-label', `知识库 ${answer.collection} 的回答`);
    const sources = normalizeCitationSources(answer.sources);
    const targets = citationTargetIds(sources);
    const badge = node('span', 'answer-mode', '未找到匹配资料');
    if (sources.length) {
      badge.dataset.mode = answer.mode;
      badge.textContent = answer.mode === 'llm' ? '模型生成的答案' : '提取式答案 · 离线';
    } else {
      badge.dataset.mode = 'empty';
    }
    card.append(node('h3', 'knowledge-base-answer-title', answer.collection), badge);
    if (answer.notice) card.append(node('p', 'answer-notice', answer.notice));
    card.append(renderAnswerWithCitations(answer.answer, sources, targets, focusCitationTarget));
    if (sources.length) {
      const sourceList = node('div', 'source-list');
      sourceList.append(...sources.map((source) => {
        const citationNumber = source.citation_number;
        const sourceCard = makeSourceCard(source, true, citationNumber, answer.collection, true, false, true, true);
        sourceCard.id = targets.get(citationNumber);
        sourceCard.tabIndex = -1;
        sourceCard.setAttribute('aria-label', `引用 [${citationNumber}]：${source.title || source.document || '未命名文档'}`);
        return sourceCard;
      }));
      card.append(node('h4', 'sources-heading', `${sources.length} 条原文引用`), sourceList);
    }
    cards.append(card);
  });
  elements.answerArea.replaceChildren(
    node('p', 'knowledge-base-comparison-question', comparison.question),
    node('p', 'knowledge-base-swipe-hint', `共 ${comparison.results.length} 个知识库，左右滑动查看其他回答`),
    cards,
  );
}

function createSourcePreviewSection(title, text = '') {
  const section = node('section', 'source-preview-section');
  section.append(node('h3', '', title));
  const content = node('p', 'source-preview-text', text);
  section.append(content);
  return { section, content };
}

function renderSourcePreviewContext(container, context, label) {
  if (!context) return;
  const item = node('article', 'source-preview-context-item');
  if (label === '命中段落') item.classList.add('is-hit');
  const heading = node('h4', '', label);
  const passageLocation = context.location ?? (context.page !== undefined && context.page !== null
    ? { page: context.page }
    : null);
  if (passageLocation) {
    heading.append(node('span', 'source-preview-context-location', formatLocation(passageLocation)));
  }
  item.append(heading, node('p', 'source-preview-text', context.text || '没有可显示的段落内容。'));
  container.append(item);
}

async function openSourcePreview(source, collection) {
  const dialog = node('dialog', 'source-preview-dialog');
  dialog.setAttribute('aria-labelledby', 'source-preview-title');
  const controller = new AbortController();
  const heading = node('header', 'source-preview-heading');
  const headingText = node('div', '');
  const title = node('h2', '', '来源段落预览');
  title.id = 'source-preview-title';
  headingText.append(
    title,
    node('p', 'source-preview-document', source.title || source.document || '未命名文档'),
  );
  const closeButton = node('button', 'text-button source-preview-close', '关闭');
  closeButton.type = 'button';
  closeButton.addEventListener('click', () => dialog.close());
  heading.append(headingText, closeButton);

  const content = node('div', 'source-preview-content');
  const copyToolbar = node('div', 'source-preview-copy-toolbar');
  const copyActions = node('div', 'source-preview-copy-actions');
  const copyButton = node('button', 'button button-outline source-preview-copy-button', '复制引用');
  copyButton.type = 'button';
  copyButton.disabled = true;
  const copyStatus = node('p', 'source-preview-copy-status');
  copyStatus.setAttribute('role', 'status');
  copyStatus.setAttribute('aria-live', 'polite');
  copyStatus.hidden = true;
  copyActions.append(copyButton, copyStatus);
  const copyFallback = node('div', 'source-preview-copy-fallback');
  copyFallback.hidden = true;
  const copyGuidance = node('p', 'source-preview-copy-guidance', '剪贴板不可用，请选择文本后复制。');
  const copyText = document.createElement('textarea');
  copyText.className = 'source-preview-copy-text';
  copyText.readOnly = true;
  copyText.rows = 6;
  copyText.setAttribute('aria-label', '可复制的引用文本');
  const selectCopyButton = node('button', 'button button-outline source-preview-copy-select-button', '选择文本');
  selectCopyButton.type = 'button';
  copyFallback.append(copyGuidance, copyText, selectCopyButton);
  copyToolbar.append(copyActions, copyFallback);
  const summary = createSourcePreviewSection('检索摘要', source.excerpt || '没有可用的检索摘要。');
  const location = createSourcePreviewSection('原文定位', formatLocation(source.location));
  const body = createSourcePreviewSection('来源正文', '正在加载命中段落…');
  const context = node('section', 'source-preview-section source-preview-neighbors');
  context.append(node('h3', '', '段落上下文'));
  const contextItems = node('div', 'source-preview-context-list');
  contextItems.append(node('p', 'source-preview-text', '正在加载相邻上下文…'));
  context.append(contextItems);
  content.append(copyToolbar, summary.section, location.section, body.section, context);
  dialog.append(heading, content);
  let citationText = '';

  const isPreviewActive = () => !controller.signal.aborted && dialog.isConnected;
  const selectCopyText = () => {
    if (!copyText.value) return;
    try {
      copyText.focus({ preventScroll: true });
    } catch {
      copyText.focus();
    }
    copyText.select();
    try {
      copyText.setSelectionRange(0, copyText.value.length);
    } catch {
      // Some browsers do not expose setSelectionRange for readonly textareas.
    }
  };
  selectCopyButton.addEventListener('click', () => {
    selectCopyText();
  });
  copyButton.addEventListener('click', async () => {
    if (!citationText || !isPreviewActive()) return;
    copyButton.disabled = true;
    copyStatus.hidden = true;
    copyStatus.dataset.state = 'busy';
    try {
      if (!navigator.clipboard || typeof navigator.clipboard.writeText !== 'function') {
        throw new Error('Clipboard API unavailable');
      }
      await navigator.clipboard.writeText(citationText);
      if (!isPreviewActive()) return;
      copyFallback.hidden = true;
      copyStatus.textContent = '已复制引用，可直接粘贴。';
      copyStatus.dataset.state = 'success';
      copyStatus.hidden = false;
    } catch (error) {
      if (!isPreviewActive()) return;
      copyText.value = citationText;
      copyFallback.hidden = false;
      copyStatus.textContent = '剪贴板不可用，请选择文本后复制。';
      copyStatus.dataset.state = 'error';
      copyStatus.hidden = false;
      selectCopyText();
    } finally {
      if (isPreviewActive()) copyButton.disabled = false;
    }
  });
  dialog.addEventListener('close', () => {
    controller.abort();
    dialog.remove();
  }, { once: true });
  document.body.append(dialog);
  dialog.showModal();

  const params = new URLSearchParams({ collection });
  try {
    const payload = await request(`/api/source-preview/${encodeURIComponent(source.id)}?${params}`, {
      signal: controller.signal,
    });
    const hit = payload.hit;
    const hitText = typeof hit?.text === 'string' ? hit.text.trim() : '';
    const hitLocation = hit?.location ?? (hit?.page !== undefined && hit?.page !== null ? { page: hit.page } : source.location);
    location.content.textContent = formatLocation(hitLocation);
    const originLabels = {
      original: '命中段落（已核对原文）',
      pdf_text: '命中段落（PDF 文本层）',
      ocr_index: '命中段落（OCR 识别与索引文本）',
      index: '命中段落（索引快照，非原文）',
    };
    body.section.querySelector('h3').textContent = originLabels[payload.text_origin] || originLabels.index;
    body.section.dataset.textOrigin = payload.text_origin || 'index';
    body.section.dataset.sourceVerified = String(Boolean(payload.source_verified));
    body.content.textContent = hitText || '没有可显示的命中段落。';
    const snapshotNotice = node(
      'p',
      `${payload.source_verified ? 'source-preview-confirmation' : 'source-preview-warning'} source-preview-source-status`,
      payload.message || '以下仅展示索引快照，非原文。',
    );
    snapshotNotice.dataset.textOrigin = payload.text_origin || 'index';
    snapshotNotice.dataset.sourceVerified = String(Boolean(payload.source_verified));
    body.section.append(snapshotNotice);
    citationText = hitText ? sourcePreviewCitationText(hitText, source, hitLocation, collection) : '';
    copyText.value = citationText;
    copyButton.disabled = !citationText;
    if (!citationText) {
      copyStatus.textContent = '当前没有可复制的命中段落。';
      copyStatus.dataset.state = 'disabled';
      copyStatus.hidden = false;
    }
    contextItems.replaceChildren();
    renderSourcePreviewContext(contextItems, payload.previous, '前一段');
    renderSourcePreviewContext(contextItems, hit, '命中段落');
    renderSourcePreviewContext(contextItems, payload.next, '后一段');
  } catch (error) {
    if (error.name === 'AbortError' || !isPreviewActive()) return;
    copyButton.disabled = true;
    copyStatus.textContent = '暂时无法准备引用文本。';
    copyStatus.dataset.state = 'error';
    copyStatus.hidden = false;
    body.section.replaceChildren(
      node('h3', '', '索引快照加载失败'),
      node('p', 'source-preview-warning', `无法加载命中段落：${error.message}`),
    );
    contextItems.replaceChildren(node('p', 'source-preview-warning', `无法加载段落上下文：${error.message}`));
  }
}

function makeSourceCard(source, compact = false, citation = '', collection = currentCollection, showAnnotations = false, sameTab = false, pinToVersion = false, showPreview = false) {
  const card = showAnnotations ? node('div', 'source-card-with-annotations') : null;
  const link = node('a', compact ? 'source-card' : 'result-card');
  if (sameTab) link.classList.add('chat-pin-source-link');
  const sourceUrl = window.localRagSourceUrl(source, collection);
  if (pinToVersion && source.content_sha256) {
    const versionedUrl = new URL(sourceUrl, window.location.origin);
    versionedUrl.searchParams.set('content_sha256', source.content_sha256);
    link.href = `${versionedUrl.pathname}${versionedUrl.search}${versionedUrl.hash}`;
  } else {
    link.href = sourceUrl;
  }
  if (!sameTab) {
    link.target = '_blank';
    link.rel = 'noreferrer';
  }
  const top = node('span', 'result-topline');
  top.append(
    node('span', 'result-document', source.title || source.document || '未命名文档'),
    node('span', 'result-location', formatLocation(source.location)),
  );
  if (citation) link.append(node('span', 'citation-marker', `[${citation}]`));
  link.append(top, node('span', 'result-excerpt', source.excerpt || '在文档上下文中打开引用原文。'));
  const openLabel = node('span', compact ? 'source-open' : 'source-link', compact ? '打开引用原文' : '打开原文');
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
  if (!showAnnotations) return link;
  const annotations = node('div', 'source-card-annotations');
  card.append(link);
  const documentId = source.document_id ?? source.annotations?.[0]?.document_id;
  const actions = node('div', 'annotation-actions');
  let hasActions = false;
  if (showPreview && source.id !== undefined && source.id !== null) {
    const preview = node('button', 'text-button source-preview-button', '查看段落预览');
    preview.type = 'button';
    preview.setAttribute('aria-label', `查看引用 [${citation || source.citation_number || ''}] 的段落预览：${source.title || source.document || '未命名文档'}`);
    preview.addEventListener('click', () => openSourcePreview(source, collection));
    actions.append(preview);
    hasActions = true;
  }
  if (documentId !== undefined && documentId !== null) {
    const browse = node('button', 'text-button annotation-jump source-annotations-browse', '查看此资料的批注');
    browse.type = 'button';
    browse.addEventListener('click', () => window.openSourceAnnotations({ documentId, collection }));
    actions.append(browse);
    hasActions = true;
  }
  if (hasActions) card.append(actions);
  card.append(annotations);
  window.sourceAnnotations?.renderRelated(annotations, source, collection);
  return card;
}

function sameChatAnswer(left, right) {
  return Boolean(left && right && left.collection === right.collection
    && left.question === right.question && left.answer === right.answer);
}

function findChatPin(answer) {
  return chatPins.find((pin) => sameChatAnswer(pin, answer)) || null;
}

function updateChatPinToggle(button, answer) {
  if (!button) return;
  const pin = findChatPin(answer);
  button.textContent = pin ? '取消收藏' : '收藏问答';
  button.dataset.pinId = pin ? String(pin.id) : '';
  button.setAttribute('aria-pressed', String(Boolean(pin)));
}

function createAnswerShareControls(answer) {
  const row = node('div', 'answer-export-row answer-share-row');
  const previewButton = node('button', 'button button-outline answer-share-preview-button', '预览分享页');
  const createButton = node('button', 'button button-outline answer-share-create-button', '生成分享页');
  const openButton = node('a', 'button button-outline answer-share-open-button', '打开分享页');
  const downloadButton = node('a', 'button button-outline answer-share-download-button', '保存 HTML');
  const revokeButton = node('button', 'button button-outline answer-share-revoke-button', '撤销分享');
  const feedback = node('span', 'answer-export-feedback answer-share-feedback');
  feedback.setAttribute('role', 'status');
  openButton.target = '_blank';
  openButton.rel = 'noopener';
  downloadButton.setAttribute('download', '');
  for (const action of [previewButton, createButton, revokeButton]) {
    action.type = 'button';
  }

  let share = null;
  let busy = false;
  function renderShareState() {
    const hasShare = Boolean(share);
    previewButton.hidden = hasShare;
    createButton.hidden = hasShare;
    openButton.hidden = !hasShare;
    downloadButton.hidden = !hasShare;
    revokeButton.hidden = !hasShare;
    if (share) {
      openButton.href = share.url;
      downloadButton.href = share.download_url;
    } else {
      openButton.removeAttribute('href');
      downloadButton.removeAttribute('href');
    }
  }
  function setBusy(value) {
    busy = value;
    previewButton.disabled = value;
    createButton.disabled = value;
    revokeButton.disabled = value;
  }
  async function runAction(action) {
    if (busy || !row.isConnected) return;
    setBusy(true);
    feedback.textContent = '';
    delete feedback.dataset.kind;
    try {
      await action();
    } catch (error) {
      feedback.textContent = error.message;
      feedback.dataset.kind = 'error';
    } finally {
      setBusy(false);
    }
  }

  previewButton.addEventListener('click', () => {
    if (busy) return;
    const previewWindow = window.open('about:blank', '_blank');
    if (!previewWindow) {
      feedback.textContent = '浏览器阻止了新窗口，请允许此工作台打开页面后重试。';
      feedback.dataset.kind = 'error';
      return;
    }
    previewWindow.opener = null;
    void runAction(async () => {
      try {
        const result = await request('/api/answer-shares/preview', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(answer),
        });
        if (previewWindow.closed) return;
        previewWindow.document.open();
        previewWindow.document.write(result.html);
        previewWindow.document.close();
        feedback.textContent = '已打开分享页预览。';
      } catch (error) {
        previewWindow.close();
        throw error;
      }
    });
  });

  createButton.addEventListener('click', () => {
    void runAction(async () => {
      const result = await request('/api/answer-shares', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(answer),
      });
      share = result.share;
      renderShareState();
      feedback.textContent = '分享页已生成，可打开链接或保存独立 HTML。';
    });
  });

  revokeButton.addEventListener('click', () => {
    void runAction(async () => {
      await request(`/api/answer-shares/${encodeURIComponent(share.token)}?collection=${encodeURIComponent(answer.collection)}`, {
        method: 'DELETE',
      });
      share = null;
      renderShareState();
      feedback.textContent = '分享页已撤销。';
    });
  });

  row.append(previewButton, createButton, openButton, downloadButton, revokeButton, feedback);
  renderShareState();
  setBusy(true);
  void request('/api/answer-shares/status', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(answer),
  }).then((result) => {
    if (!row.isConnected) return;
    share = result.share;
    renderShareState();
  }).catch((error) => {
    if (!row.isConnected) return;
    feedback.textContent = error.message;
    feedback.dataset.kind = 'error';
  }).finally(() => {
    setBusy(false);
  });
  return row;
}

function renderChatPinsHomeList() {
  if (!chatPins.length) {
    const empty = node('p', 'chat-pins-empty', chatPinsLoaded
      ? '还没有收藏问答。提问后点击“收藏问答”即可在这里回看。'
      : '正在加载收藏…');
    elements.chatPinsHomeList.replaceChildren(empty);
    return;
  }
  const cards = chatPins.map((pin) => {
    const card = node('article', 'chat-pin-card');
    card.dataset.pinId = String(pin.id);
    const copy = node('div', 'chat-pin-card-copy');
    copy.append(node('h3', 'chat-pin-question', pin.question));
    copy.append(node('p', 'chat-pin-preview', pin.answer));
    const actions = node('div', 'chat-pin-card-actions');
    const openButton = node('button', 'button button-green chat-pin-open-button', '打开回答');
    openButton.type = 'button';
    openButton.addEventListener('click', () => {
      renderChatPinDetail(pin);
      elements.chatPinDetail.scrollIntoView({ behavior: 'smooth', block: 'start' });
      const activeAnswer = currentAnswerForExport;
      if (sameChatAnswer(pin, activeAnswer)) {
        const toggle = document.querySelector('#chat-pin-toggle-button');
        updateChatPinToggle(toggle, activeAnswer);
      }
    });
    const removeButton = node('button', 'button button-outline chat-pin-remove-button', '取消收藏');
    removeButton.type = 'button';
    removeButton.setAttribute('aria-label', `取消收藏：${pin.question}`);
    removeButton.addEventListener('click', () => {
      void removeChatPin(pin, removeButton);
    });
    actions.append(openButton, removeButton);
    card.append(copy, actions);
    return card;
  });
  elements.chatPinsHomeList.replaceChildren(...cards);
}

function renderChatPinDetail(pin) {
  if (!pin) {
    elements.chatPinDetail.replaceChildren();
    elements.chatPinDetail.hidden = true;
    return;
  }
  const article = node('article', 'chat-pin-open-answer');
  article.id = 'chat-pin-open-answer';
  article.append(node('p', 'eyebrow', '收藏的回答'));
  article.append(node('h3', 'chat-pin-detail-question', pin.question));
  article.append(node('p', 'answer-text', pin.answer));
  const sources = Array.isArray(pin.sources) ? pin.sources : [];
  if (sources.length) {
    const sourceList = node('div', 'source-list chat-pin-source-list');
    sourceList.append(...sources.map((source, index) => (
      makeSourceCard(source, true, index + 1, pin.collection, false, true)
    )));
    article.append(node('h4', 'sources-heading', '文档中的依据'), sourceList);
  } else {
    article.append(node('p', 'chat-pin-no-sources', '此回答没有保存引用来源。'));
  }
  article.append(createAnswerShareControls({
    question: pin.question,
    answer: pin.answer,
    collection: pin.collection || currentCollection,
    mode: pin.mode || '',
    sources,
  }));
  elements.chatPinDetail.replaceChildren(article);
  elements.chatPinDetail.hidden = false;
}

function setChatPinFeedback(message, kind = 'success') {
  elements.chatPinsHomeFeedback.textContent = message;
  elements.chatPinsHomeFeedback.dataset.kind = kind;
  elements.chatPinsHomeFeedback.hidden = !message;
}

async function refreshChatPins() {
  const collection = currentCollection;
  const requestVersion = ++chatPinsRequestVersion;
  if (collection !== chatPinsCollection) {
    chatPins = [];
    chatPinsLoaded = false;
    renderChatPinsHomeList();
  }
  elements.chatPinsRefreshButton.disabled = true;
  try {
    const result = await request(`/api/chat-pins?collection=${encodeURIComponent(collection)}`);
    if (requestVersion !== chatPinsRequestVersion || collection !== currentCollection) return;
    chatPins = result.pins || [];
    chatPinsCollection = collection;
    chatPinsLoaded = true;
    renderChatPinsHomeList();
    updateChatPinToggle(document.querySelector('#chat-pin-toggle-button'), currentAnswerForExport);
    setChatPinFeedback('');
  } catch (error) {
    if (requestVersion !== chatPinsRequestVersion || collection !== currentCollection) return;
    setChatPinFeedback(error.message, 'error');
    if (!chatPins.length) {
      chatPinsLoaded = true;
      elements.chatPinsHomeList.replaceChildren(node('p', 'chat-pins-empty', '收藏暂时无法加载，请刷新重试。'));
    }
  } finally {
    if (requestVersion === chatPinsRequestVersion) elements.chatPinsRefreshButton.disabled = false;
  }
}

async function removeChatPin(pin, button = null) {
  if (button?.disabled) return;
  if (button) button.disabled = true;
  const collection = pin.collection || currentCollection;
  try {
    await request(`/api/chat-pins/${encodeURIComponent(pin.id)}?collection=${encodeURIComponent(collection)}`, {
      method: 'DELETE',
    });
    chatPins = chatPins.filter((item) => item.id !== pin.id);
    renderChatPinsHomeList();
    updateChatPinToggle(document.querySelector('#chat-pin-toggle-button'), currentAnswerForExport);
    setChatPinFeedback('已取消收藏；当前回答和来源仍可查看。');
  } catch (error) {
    setChatPinFeedback(error.message, 'error');
  } finally {
    if (button) button.disabled = false;
  }
}

async function toggleChatPin(answer, button, feedback) {
  if (button.disabled || currentAnswerForExport !== answer || answer.collection !== currentCollection) return;
  button.disabled = true;
  feedback.textContent = '';
  delete feedback.dataset.kind;
  try {
    const existing = findChatPin(answer);
    if (existing) {
      await request(`/api/chat-pins/${encodeURIComponent(existing.id)}?collection=${encodeURIComponent(answer.collection)}`, {
        method: 'DELETE',
      });
      chatPins = chatPins.filter((pin) => pin.id !== existing.id);
      renderChatPinsHomeList();
      feedback.textContent = '已取消收藏；当前回答和来源仍可查看。';
    } else {
      const result = await request('/api/chat-pins', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(answer),
      });
      chatPins = [result.pin, ...chatPins];
      renderChatPinsHomeList();
      feedback.textContent = '已收藏，可从知识库首页快速回看。';
    }
    updateChatPinToggle(button, answer);
  } catch (error) {
    feedback.textContent = error.message;
    feedback.dataset.kind = 'error';
  } finally {
    button.disabled = false;
  }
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
    const columnType = { TEXT: '文本', NUMBER: '数值' }[column.type] || column.type || '文本';
    item.append(
      node('strong', '', column.name),
      node('span', '', `${columnType} · ${sample === null || sample === undefined || sample === '' ? '无示例值' : sample}`),
    );
    return item;
  }));
}

function renderTableList(tables) {
  if (!tables.length) {
    elements.tableList.replaceChildren(node('p', 'faq-muted', '此资料集中还没有表格。请在上方添加 CSV 或 XLSX 工作簿。'));
    return;
  }
  elements.tableList.replaceChildren(...tables.map((table) => {
    const button = node('button', 'table-library-item');
    button.type = 'button';
    button.classList.toggle('is-selected', currentTableId === table.table_id);
    button.append(
      node('strong', '', table.filename),
      node('span', '', `${table.format.toUpperCase()} · ${table.row_count ?? '—'} 行`),
    );
    button.addEventListener('click', () => selectTable(table));
    return button;
  }));
}

async function refreshTableList(preferredId = currentTableId) {
  const collection = currentCollection;
  const revision = collectionRevision;
  elements.tableList.replaceChildren(node('p', 'faq-muted', '正在加载表格…'));
  const payload = await request(tablePath(collection));
  if (collection !== currentCollection || revision !== collectionRevision) return;
  const tables = payload.tables || [];
  currentTables = tables;
  updateKnowledgeArchiveAvailability();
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
  const labels = { sum: '求和', avg: '平均值', count: '统计行数', rows: '显示匹配行' };
  const parts = [labels[operation] || '计算'];
  if (metric && ['sum', 'avg'].includes(operation)) parts[0] += `（${metric}）`;
  if (groupBy) parts.push(`按 ${groupBy} 分组`);
  if (filterColumn && filterValue) {
    const operator = elements.tableFilterOperator.selectedOptions[0]?.textContent || '等于';
    parts.push(`筛选条件：${filterColumn} ${operator}“${filterValue}”`);
  }
  elements.tablePlan.textContent = parts.join(' · ');
  const needsMetric = ['sum', 'avg'].includes(operation);
  elements.tableMetricLabel.hidden = !needsMetric;
  elements.tableMetric.required = needsMetric;
  elements.tableCalculateButton.disabled = needsMetric && !metric;
}

function renderTableRows(payload) {
  const columns = tableColumns(payload.columns);
  const header = node('tr');
  header.append(node('th', '', '来源行'));
  columns.forEach((name) => header.append(node('th', '', name)));
  const head = node('thead');
  head.append(header);
  const body = node('tbody');
  (payload.rows || []).forEach((sourceRow) => {
    const row = node('tr');
    const numberCell = node('td');
    const sourceLink = node('a', 'table-source-link', `第 ${sourceRow.source_row} 行`);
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
      if (isBlank) link.setAttribute('aria-label', `${name} 列，第 ${sourceRow.source_row} 行，空单元格`);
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
    const cell = node('td', 'table-empty-cell', '此页没有可显示的行。');
    cell.colSpan = columns.length + 1;
    empty.append(cell);
    body.append(empty);
  }
  const table = node('table', 'table-preview-grid');
  table.append(head, body);
  elements.tablePreview.replaceChildren(table);
  const start = payload.row_count ? payload.offset + 1 : 0;
  const end = Math.min(payload.offset + payload.rows.length, payload.row_count);
  elements.tablePageSummary.textContent = `共 ${payload.row_count} 行，当前显示 ${start}–${end} 行`;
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
  elements.tablePreview.replaceChildren(node('div', 'loading-state', '正在加载数据行…'));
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
  elements.tableSummary.textContent = `${preview.filename} · ${preview.row_count} 行 · ${preview.columns.length} 列`;
  renderTableColumns(preview.columns, preview.preview || []);
  const numericColumns = preview.columns.filter((column) => column.type === 'NUMBER');
  setSelectOptions(elements.tableMetric, numericColumns);
  setSelectOptions(elements.tableGroupBy, preview.columns, '不分组');
  setSelectOptions(elements.tableFilterColumn, preview.columns, '不筛选');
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
  content.append(node('p', 'table-answer-text', result.answer || '没有返回答案。'));

  if (result.calculation) {
    const calculation = node('section', 'table-calculation');
    calculation.append(node('h3', 'table-calculation-title', '根据来源行计算'));
    const operationLabels = { sum: '求和', avg: '平均值', average: '平均值', count: '计数', rows: '筛选记录' };
    const description = [operationLabels[result.calculation.operation] || result.calculation.operation, result.calculation.metric, result.calculation.group_by]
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
    const download = node('a', 'button button-outline table-download', '下载结果 CSV');
    download.href = result.csv_url;
    download.download = '';
    content.append(download);
  }

  if (result.source_rows?.length) {
    const sources = node('section', 'table-sources');
    sources.append(node('h3', '', `来源依据 · ${result.source_rows.length} 行`));
    const sourceList = node('div', 'table-source-list');
    result.source_rows.forEach((source) => {
      const row = node('article', 'table-source-row');
      const rowLink = node('a', 'table-source-row-link', `${source.title || currentTable?.filename || '来源表格'} · ${source.location || `第 ${source.row} 行`}`);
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
  elements.connection.textContent = '已连接';
  elements.connection.dataset.state = 'ready';
  const documents = status.documents ?? 0;
  const passages = status.passages ?? 0;
  elements.collectionCount.textContent = `${documents} 份文档 · ${passages} 个原文片段`;
  const ocr = status.ocr || {};
  if (ocr.available) {
    elements.ocrNote.textContent = ocr.message || 'OCR 已就绪。Tesseract 会在本机识别页面，引用会保留页码。';
    elements.ocrNote.dataset.state = 'ready';
  } else {
    elements.ocrNote.textContent = ocr.message || '扫描版 PDF 的 OCR 暂不可用。请安装 Tesseract、pytesseract 和 pypdfium2 以启用此功能。';
    elements.ocrNote.dataset.state = 'missing';
  }
}

async function refreshStatus(collectionName = currentCollection) {
  const collection = collectionName;
  const revision = collection === currentCollection ? collectionRevision : null;
  const requestVersion = ++statusRequestVersion;
  const status = await request(`/api/status?collection=${encodeURIComponent(collection)}`);
  if (collection === currentCollection && revision === collectionRevision && requestVersion === statusRequestVersion) {
    renderStatus(status);
  }
  return status;
}

async function showPdfImportPage() {
  const documentId = Number(elements.pdfPreviewDocument.value);
  const page = Number(elements.pdfPreviewPage.value);
  if (!documentId || !Number.isInteger(page) || page < 1) return;
  const collection = pdfPreviewCollection;
  const requestVersion = ++pdfPreviewRequestVersion;
  const query = `collection=${encodeURIComponent(collection)}`;
  const pagePath = `/api/documents/${documentId}/pages/${page}`;
  elements.pdfPreviewText.textContent = '正在读取页面识别文字…';
  elements.pdfPreviewImage.alt = `正在加载第 ${page} 页扫描图`;
  elements.pdfPreviewImage.hidden = true;
  elements.pdfPreviewImage.closest('figure').querySelector('figcaption').textContent = `原始 PDF 第 ${page} 页`;
  elements.pdfPreviewImage.onload = () => {
    if (requestVersion === pdfPreviewRequestVersion) elements.pdfPreviewImage.hidden = false;
  };
  elements.pdfPreviewImage.onerror = () => {
    if (requestVersion !== pdfPreviewRequestVersion) return;
    elements.pdfPreviewImage.hidden = true;
    elements.pdfPreviewImage.closest('figure').querySelector('figcaption').textContent =
      '页面图像暂不可用，请打开原始 PDF 查看。';
  };
  elements.pdfPreviewImage.src = `${pagePath}/image.png?${query}`;
  elements.pdfPreviewOriginal.href = `/api/documents/${documentId}/file.pdf?${query}#page=${page}&toolbar=0&view=FitH`;
  try {
    const result = await request(`${pagePath}?${query}`);
    if (requestVersion !== pdfPreviewRequestVersion) return;
    elements.pdfPreviewText.textContent = result.text || '此页没有可搜索的文字层或 OCR 结果。';
  } catch (error) {
    if (requestVersion === pdfPreviewRequestVersion) {
      elements.pdfPreviewText.textContent = `无法读取页面文字：${error.message}`;
    }
  }
}

function showPdfImportPreview(documents, collectionName) {
  const pdfDocuments = Array.isArray(documents) ? documents : [];
  if (!pdfDocuments.length) {
    pdfPreviewRequestVersion += 1;
    pdfPreviewCollection = collectionName || currentCollection;
    elements.pdfImportPreview.hidden = true;
    elements.pdfPreviewDocument.replaceChildren();
    elements.pdfPreviewPage.value = '1';
    elements.pdfPreviewPage.max = '1';
    elements.pdfPreviewImage.removeAttribute('src');
    elements.pdfPreviewText.textContent = '';
    elements.pdfPreviewOriginal.removeAttribute('href');
    return;
  }
  pdfPreviewCollection = collectionName;
  elements.pdfPreviewDocument.replaceChildren(...pdfDocuments.map((document) => {
    const option = new Option(`${document.title} · ${document.page_count} 页`, document.document_id);
    option.dataset.pageCount = document.page_count;
    return option;
  }));
  elements.pdfPreviewPage.value = '1';
  elements.pdfPreviewPage.max = String(pdfDocuments[0].page_count);
  elements.pdfImportPreview.hidden = false;
  void showPdfImportPage();
}

elements.pdfPreviewDocument.addEventListener('change', () => {
  const option = elements.pdfPreviewDocument.selectedOptions[0];
  if (!option) return;
  elements.pdfPreviewPage.max = option.dataset.pageCount;
  elements.pdfPreviewPage.value = '1';
  void showPdfImportPage();
});

elements.pdfPreviewPage.addEventListener('change', () => {
  const pageCount = Number(elements.pdfPreviewPage.max);
  const requestedPage = Number(elements.pdfPreviewPage.value);
  const page = Number.isInteger(requestedPage)
    ? Math.max(1, Math.min(requestedPage, pageCount))
    : 1;
  elements.pdfPreviewPage.value = String(page);
  void showPdfImportPage();
});

function updateSearchCollectionScope() {
  elements.searchCollectionSelect.replaceChildren(
    ...[...elements.collectionSelect.options].map((option) => option.cloneNode(true)),
  );
  elements.searchCollectionSelect.value = currentCollection;
  elements.searchCollectionSelect.disabled = elements.collectionSelect.disabled;
  elements.searchCollectionHint.textContent = elements.collectionSelect.disabled
    ? '当前没有可用的资料集，请确认服务已连接。'
    : `当前检索范围：资料集“${currentCollection}”。仅搜索此资料集内的资料，不会搜索其他资料集。`;
}

function collectionChanged({ restore = false } = {}) {
  const initialLoad = collectionRevision === 0;
  updateSearchCollectionScope();
  invalidateFolderImportPreview();
  window.questionSourceFilters.reset(currentCollection);
  collectionRevision += 1;
  documentRequestVersion += 1;
  searchRequestVersion += 1;
  cancelSearchExport();
  resetSearchResultControls();
  showPdfImportPreview([], currentCollection);
  obsidianRequestVersion += 1;
  obsidianPreviewState = null;
  elements.obsidianPreview.replaceChildren();
  elements.obsidianPreview.hidden = true;
  elements.obsidianImportButton.disabled = true;
  elements.obsidianFeedback.hidden = true;
  elements.obsidianImportErrors.replaceChildren();
  elements.obsidianImportErrors.hidden = true;
  localStorage.setItem('local-rag-current-collection', currentCollection);
  const workspaceUrl = new URL(window.location.href);
  workspaceUrl.searchParams.set('collection', currentCollection);
  window.history.replaceState(null, '', workspaceUrl);
  elements.importTarget.textContent = currentCollection;
  elements.collectionCount.textContent = '正在加载此空间的资料…';
  elements.documentList.replaceChildren(node('div', 'loading-state', '正在加载当前知识库空间的资料…'));
  elements.compareSourcePicker.replaceChildren();
  elements.filterFile.replaceChildren(node('option', '', '所有文档'));
  elements.filterType.replaceChildren(node('option', '', '所有类型'));
  clearAnswerFilters();
  renderDocumentTagFilters([]);
  loadedDocuments = [];
  elements.offlineBundlePreviewButton.disabled = true;
  elements.offlineBundleExportButton.disabled = true;
  updateKnowledgeArchiveAvailability();
  const archiveFile = elements.knowledgeArchiveFile.files?.[0];
  setKnowledgeArchiveFeedback(archiveFile ? `已选择“${archiveFile.name}”，将导入“${currentCollection}”。` : '');
  if (!sourceCollectionImportBusy && !sourceCollectionExportBusy) {
    const transferFile = elements.sourceCollectionTransferFile.files?.[0];
    setSourceCollectionTransferFeedback(transferFile ? `已选择“${transferFile.name}”，将导入“${currentCollection}”。` : '');
    clearSourceCollectionTransferDocuments();
  }
  elements.offlineBundleEntrypointLink.hidden = true;
  elements.offlineBundleArchiveLink.hidden = true;
  elements.offlineBundleEntrypointLink.removeAttribute('href');
  elements.offlineBundleArchiveLink.removeAttribute('href');
  elements.offlineBundlePreview.hidden = true;
  elements.offlineBundlePreview.replaceChildren();
  setOfflineBundleFeedback('');
  currentAnswerForExport = null;
  versionCompareMode = false;
  versionOldDocumentId = null;
  versionNewDocumentId = null;
  currentVersionComparison = null;
  currentVersionComparisonMarkdown = '';
  elements.versionComparePicker.hidden = true;
  elements.versionComparisonPanel.hidden = true;
  document.querySelector('.documents-panel').classList.remove('is-version-compare-mode');
  elements.compareSourcePicker.querySelectorAll('input[type="checkbox"]').forEach((input) => {
    input.checked = false;
  });
  currentComparisonMatrix = null;
  elements.comparisonResult.hidden = true;
  elements.downloadComparisonMarkdown.disabled = true;
  elements.downloadComparisonCsv.disabled = true;
  elements.compareFeedback.hidden = true;
  updateCompareAvailability();
  refreshComparisonMatrices().catch((error) => showComparisonFeedback(error.message, 'error'));
  setButtonBusy(elements.searchButton, false, '搜索');
  resetConversation({ clearSelection: !initialLoad });
  showEmpty(elements.searchResults, '搜索已导入的原文片段', '结果会显示原始文档中的位置。');
  window.dispatchEvent(new CustomEvent('collectionchange', { detail: { collection: currentCollection, restore } }));
}

const workspaceViews = new Set([
  'workspace', 'faq', 'faq-books', 'batch', 'tables', 'study-cards',
  'glossaries', 'annotations', 'answer-bookmarks', 'answer-notes', 'knowledge-base-compare',
]);
let workspaceRestoreVersion = 0;

function updateWorkspaceUrl(view, detail = {}) {
  const url = new URL(window.location.href);
  const previousView = url.searchParams.get('view') || 'workspace';
  url.searchParams.set('view', view);
  url.searchParams.set('collection', currentCollection);
  if (view === 'answer-bookmarks') {
    url.searchParams.delete('note');
    if (detail.bookmarkId !== undefined && detail.bookmarkId !== null) {
      url.searchParams.delete('query');
      url.searchParams.delete('topic');
      url.searchParams.set('bookmark', String(detail.bookmarkId));
    } else if (!detail.restore && previousView !== 'answer-bookmarks') {
      url.searchParams.delete('query');
      url.searchParams.delete('topic');
      url.searchParams.delete('bookmark');
    }
  } else if (view === 'answer-notes') {
    url.searchParams.delete('topic');
    url.searchParams.delete('bookmark');
    if (detail.noteId !== undefined && detail.noteId !== null) {
      url.searchParams.delete('query');
      url.searchParams.set('note', String(detail.noteId));
    } else if (!detail.restore && previousView !== 'answer-notes') {
      url.searchParams.delete('query');
      url.searchParams.delete('note');
    }
  } else {
    url.searchParams.delete('query');
    url.searchParams.delete('topic');
    url.searchParams.delete('bookmark');
    url.searchParams.delete('note');
  }
  const historyMethod = detail.restore || previousView === view && detail.bookmarkId == null && detail.noteId == null
    ? 'replaceState'
    : 'pushState';
  window.history[historyMethod](null, '', url);
}

function setWorkspaceView(view, detail = {}) {
  updateWorkspaceUrl(view, detail);
  const showFaq = view === 'faq';
  const showFaqBooks = view === 'faq-books';
  const showBatch = view === 'batch';
  const showTables = view === 'tables';
  const showStudyCards = view === 'study-cards';
  const showGlossaries = view === 'glossaries';
  const showAnnotations = view === 'annotations';
  const showAnswerBookmarks = view === 'answer-bookmarks';
  const showAnswerNotes = view === 'answer-notes';
  const showKnowledgeBaseCompare = view === 'knowledge-base-compare';
  elements.knowledgeBaseCompareEnabled.checked = showKnowledgeBaseCompare;
  updateKnowledgeBaseCompareMode();
  const workspace = document.querySelector('.workspace');
  workspace.classList.toggle('show-faq-builder', showFaq);
  workspace.classList.toggle('show-faq-books', showFaqBooks);
  workspace.classList.toggle('show-study-cards', showStudyCards);
  workspace.classList.toggle('show-batch-answers', showBatch);
  workspace.classList.toggle('show-tables', showTables);
  workspace.classList.toggle('show-glossaries', showGlossaries);
  workspace.classList.toggle('show-annotations', showAnnotations);
  workspace.classList.toggle('show-answer-bookmarks', showAnswerBookmarks);
  workspace.classList.toggle('show-answer-notes', showAnswerNotes);
  document.querySelector('#faq-builder').hidden = !showFaq;
  document.querySelector('#faq-books-view').hidden = !showFaqBooks;
  document.querySelector('#study-cards-view').hidden = !showStudyCards;
  elements.batchPanel.hidden = !showBatch;
  elements.tablesPanel.hidden = !showTables;
  elements.glossariesPanel.hidden = !showGlossaries;
  elements.annotationsPanel.hidden = !showAnnotations;
  elements.answerBookmarksPanel.hidden = !showAnswerBookmarks;
  elements.answerNotesPanel.hidden = !showAnswerNotes;
  elements.chatPinsHomePanel.hidden = view !== 'workspace';
  elements.showWorkspaceView.classList.toggle('is-active', !showFaq && !showFaqBooks && !showBatch && !showTables && !showStudyCards && !showGlossaries && !showAnnotations && !showAnswerBookmarks && !showAnswerNotes && !showKnowledgeBaseCompare);
  elements.showWorkspaceView.setAttribute('aria-pressed', String(!showFaq && !showFaqBooks && !showBatch && !showTables && !showStudyCards && !showGlossaries && !showAnnotations && !showAnswerBookmarks && !showAnswerNotes && !showKnowledgeBaseCompare));
  elements.showKnowledgeBaseCompareView.classList.toggle('is-active', showKnowledgeBaseCompare);
  elements.showKnowledgeBaseCompareView.setAttribute('aria-pressed', String(showKnowledgeBaseCompare));
  elements.showTablesView.classList.toggle('is-active', showTables);
  elements.showTablesView.setAttribute('aria-pressed', String(showTables));
  elements.showFaqView.classList.toggle('is-active', showFaq);
  elements.showFaqView.setAttribute('aria-pressed', String(showFaq));
  elements.showFaqBooksView.classList.toggle('is-active', showFaqBooks);
  elements.showFaqBooksView.setAttribute('aria-pressed', String(showFaqBooks));
  elements.showGlossariesView.classList.toggle('is-active', showGlossaries);
  elements.showGlossariesView.setAttribute('aria-pressed', String(showGlossaries));
  elements.showAnnotationsView.classList.toggle('is-active', showAnnotations);
  elements.showAnnotationsView.setAttribute('aria-pressed', String(showAnnotations));
  elements.showAnswerBookmarksView.classList.toggle('is-active', showAnswerBookmarks);
  elements.showAnswerBookmarksView.setAttribute('aria-pressed', String(showAnswerBookmarks));
  elements.showAnswerNotesView.classList.toggle('is-active', showAnswerNotes);
  elements.showAnswerNotesView.setAttribute('aria-pressed', String(showAnswerNotes));
  elements.showBatchAnswersView.classList.toggle('is-active', showBatch);
  elements.showBatchAnswersView.setAttribute('aria-pressed', String(showBatch));
  elements.showStudyCardsView.classList.toggle('is-active', showStudyCards);
  elements.showStudyCardsView.setAttribute('aria-pressed', String(showStudyCards));
  if (showAnswerBookmarks) {
    document.querySelector('#page-title').textContent = '重新打开收藏的回答和来源。';
    document.querySelector('.welcome-row .eyebrow').textContent = '问答笔记';
    document.querySelector('.welcome-copy').textContent = '按问题或关键词搜索已保存的回答，并从引用继续阅读原文。';
    window.dispatchEvent(new CustomEvent('answerbookmarksopen', { detail }));
  } else if (showAnswerNotes) {
    document.querySelector('#page-title').textContent = '重新打开保存的回答和引用。';
    document.querySelector('.welcome-row .eyebrow').textContent = '引用笔记';
    document.querySelector('.welcome-copy').textContent = '搜索已保存的结论，查看所选原文片段，并从引用跳回文档位置。';
    window.dispatchEvent(new CustomEvent('answernotesopen', { detail }));
  } else if (showKnowledgeBaseCompare) {
    document.querySelector('#page-title').textContent = '并排比较各知识库的回答。';
    document.querySelector('.welcome-row .eyebrow').textContent = '知识库对比';
    document.querySelector('.welcome-copy').textContent = '选择多个知识库，提交同一个问题，再打开引用原文核对资料覆盖情况。';
  } else if (showBatch) {
    document.querySelector('#page-title').textContent = '针对资料集批量回答问题。';
    document.querySelector('.welcome-row .eyebrow').textContent = '批量问答';
    document.querySelector('.welcome-copy').textContent = '保存带引用的答案、重新运行单个问题，并导出结果。';
    refreshBatchRuns().catch((error) => showBatchFeedback(error.message, 'error'));
  } else if (showTables) {
    document.querySelector('#page-title').textContent = '查看资料集中的表格。';
    document.querySelector('.welcome-row .eyebrow').textContent = '表格';
    document.querySelector('.welcome-copy').textContent = '浏览电子表格行、计算筛选后的汇总结果，并打开来源单元格。';
    refreshTableList().catch((error) => showTableFeedback(error.message, 'error'));
  } else if (showStudyCards) {
    document.querySelector('#page-title').textContent = '练习资料中的知识。';
    document.querySelector('.welcome-row .eyebrow').textContent = '学习卡片';
    document.querySelector('.welcome-copy').textContent = '根据所选文档创建卡组，再结合对应原文复习答案。';
  } else if (showFaq) {
    document.querySelector('#page-title').textContent = '构建并分享带原文依据的 FAQ。';
    document.querySelector('.welcome-row .eyebrow').textContent = 'FAQ 构建器';
    document.querySelector('.welcome-copy').textContent = '选择来源、检查有依据的答案，并下载可独立阅读的 FAQ。';
  } else if (showFaqBooks) {
    document.querySelector('#page-title').textContent = '整理并分享已核对的问答。';
    document.querySelector('.welcome-row .eyebrow').textContent = '常见问题手册';
    document.querySelector('.welcome-copy').textContent = '编辑问答，保留原文摘录，并导出可离线阅读的手册。';
    window.dispatchEvent(new Event('faqbooksopen'));
  } else if (showGlossaries) {
    document.querySelector('#page-title').textContent = '从资料中整理术语，沿着原文继续阅读。';
    document.querySelector('.welcome-row .eyebrow').textContent = '术语表';
    document.querySelector('.welcome-copy').textContent = '选择资料、编辑解释并保留每个词条的来源位置。';
    window.dispatchEvent(new Event('glossariesopen'));
  } else if (showAnnotations) {
    document.querySelector('#page-title').textContent = '回看你在资料中留下的批注。';
    document.querySelector('.welcome-row .eyebrow').textContent = '我的批注';
    document.querySelector('.welcome-copy').textContent = '搜索批注或按资料筛选，再从摘录跳回原文位置。';
    window.dispatchEvent(new Event('annotationsview'));
  } else {
    document.querySelector('#page-title').textContent = '在资料中找到答案。';
    document.querySelector('.welcome-row .eyebrow').textContent = '文档工作台';
    document.querySelector('.welcome-copy').textContent = '搜索资料集或直接提问，每个答案都会链接到对应来源。';
  }
}

window.openSourceAnnotations = async ({ query = '', documentId = '', collection = currentCollection } = {}) => {
  const collectionExists = availableCollections.some((item) => item.name === collection);
  if (collectionExists && collection !== currentCollection) {
    currentCollection = collection;
    elements.collectionSelect.value = collection;
    collectionChanged();
    try {
      await Promise.all([refreshStatus(), refreshDocuments()]);
    } catch (error) {
      showCollectionFeedback(error.message, 'error');
    }
    if (collection !== currentCollection) return;
  }
  setWorkspaceView('annotations');
  await window.sourceAnnotations?.openBrowser({ query, documentId, collection: currentCollection });
};

async function restoreWorkspaceFromUrl() {
  const restoreVersion = ++workspaceRestoreVersion;
  const requestedUrl = window.location.href;
  const params = new URL(requestedUrl).searchParams;
  const requestedCollection = params.get('collection');
  if (requestedCollection && availableCollections.some((item) => item.name === requestedCollection)
      && requestedCollection !== currentCollection) {
    currentCollection = requestedCollection;
    elements.collectionSelect.value = currentCollection;
    collectionChanged({ restore: true });
    await Promise.all([refreshStatus(), refreshDocuments()]);
  }
  if (restoreVersion !== workspaceRestoreVersion || window.location.href !== requestedUrl) return;
  const requestedView = params.get('view');
  const view = workspaceViews.has(requestedView) ? requestedView : 'workspace';
  setWorkspaceView(view, { restore: true });
}

window.addEventListener('popstate', () => {
  if (availableCollections.length) restoreWorkspaceFromUrl();
});

function showBatchFeedback(message, kind = 'success') {
  elements.batchFeedback.textContent = message;
  elements.batchFeedback.dataset.kind = kind;
  elements.batchFeedback.hidden = !message;
}

function batchSourceLink(source, runCollection) {
  const card = node('div', 'batch-source');
  const title = source.title || source.document || '未命名来源';
  const location = formatLocation(source.location);
  const sourceAnchor = node('a', 'batch-source-title', title);
  sourceAnchor.href = window.localRagSourceUrl(source, runCollection);
  sourceAnchor.target = '_blank';
  sourceAnchor.rel = 'noreferrer';
  card.append(sourceAnchor);
  if (source.page) {
    const pageAnchor = node('a', 'batch-page-link', `第 ${source.page} 页`);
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
    elements.batchRunList.replaceChildren(node('p', 'faq-muted', '此资料集中还没有已保存的运行记录。'));
    return;
  }
  elements.batchRunList.replaceChildren(...batchRuns.map((summary) => {
    const button = node('button', 'batch-run-option');
    button.type = 'button';
    button.classList.toggle('is-selected', currentBatchRun?.id === summary.id);
    button.append(
      node('strong', '', summary.name || '问题集'),
      node('span', '', `${summary.count ?? summary.questions ?? 0} 个问题`),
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
    elements.batchRunMatrix.replaceChildren(node('div', 'faq-empty-state', '尚未选择运行记录'));
    return;
  }
  const heading = node('div', 'batch-result-heading');
  heading.append(
    node('h3', '', run.name || '问题集'),
    node('span', '', `${run.items.length} 个问题 · ${run.created_at || ''}`),
  );
  const tableWrap = node('div', 'batch-table-wrap');
  const table = node('table', 'batch-answer-table');
  const thead = document.createElement('thead');
  const header = document.createElement('tr');
  ['问题', '答案', '依据', ''].forEach((label) => header.append(node('th', '', label)));
  thead.append(header);
  const tbody = document.createElement('tbody');
  run.items.forEach((item, index) => {
    const row = document.createElement('tr');
    row.append(node('th', 'batch-question-cell', item.question || `问题 ${index + 1}`));

    const answerCell = document.createElement('td');
    const answer = node('p', 'batch-answer-text', item.answer || (item.unanswered ? '此资料集中没有找到答案。' : '没有返回答案。'));
    answerCell.append(answer);
    row.append(answerCell);

    const evidenceCell = document.createElement('td');
    const sources = Array.isArray(item.sources) ? item.sources : [];
    const status = node('span', item.unanswered ? 'batch-state is-unanswered' : 'batch-state', item.unanswered ? '未回答' : `${formatBatchConfidence(item.confidence)}`);
    evidenceCell.append(status);
    if (sources.length) {
      const evidence = node('div', 'batch-evidence-list');
      evidence.append(...sources.map((source) => batchSourceLink(source, run.collection)));
      evidenceCell.append(evidence);
    }
    row.append(evidenceCell);

    const actionCell = document.createElement('td');
    const rerun = node('button', 'button button-outline batch-rerun-button', batchBusyIndex === index ? '正在重新运行…' : '重新运行');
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
    return `置信度 ${Math.round(percent)}%`;
  }
  if (typeof confidence === 'string' && confidence) return `置信度 ${confidence}`;
  return '有原文依据';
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
  showBatchFeedback('正在根据所选资料集重新回答此问题…');
  try {
    const run = await request(`/api/batch-answers/${encodeURIComponent(currentBatchRun.id)}/questions/${questionIndex}/rerun`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection: currentCollection, offline: elements.batchOffline.checked }),
    });
    batchBusyIndex = null;
    renderBatchRun(run);
    showBatchFeedback('问题已重新运行并保存。');
    await refreshBatchRuns();
  } catch (error) {
    batchBusyIndex = null;
    renderBatchRun(currentBatchRun);
    showBatchFeedback(error.message, 'error');
  }
}

async function downloadBatchExport(format) {
  if (!currentBatchRun) return;
  showBatchFeedback(`正在准备 ${format.toUpperCase()} 导出…`);
  try {
    const response = await fetch(
      `/api/batch-answers/${encodeURIComponent(currentBatchRun.id)}/export?collection=${encodeURIComponent(currentCollection)}&format=${encodeURIComponent(format)}`,
    );
    if (!response.ok) {
      let message = `导出失败（${response.status}）`;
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
    showBatchFeedback(`已下载 ${format.toUpperCase()} 答案包。`);
  } catch (error) {
    showBatchFeedback(error.message, 'error');
  }
}

async function refreshCollections() {
  const payload = await request('/api/collections');
  const collections = payload.collections || [];
  availableCollections = collections;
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
    const option = node('option', '', '没有资料集');
    option.value = '';
    elements.collectionSelect.append(option);
  }
  elements.collectionSelect.value = currentCollection;
  elements.collectionSelect.disabled = !collections.length;
  updateSearchCollectionScope();
  elements.renameCollectionButton.disabled = currentCollection === 'default';
  elements.deleteCollectionButton.disabled = currentCollection === 'default';
  renderKnowledgeBaseOptions();
  if (previous !== currentCollection) collectionChanged();
}

function showCollectionFeedback(message, kind = 'success') {
  elements.collectionFeedback.textContent = message;
  elements.collectionFeedback.dataset.kind = kind;
  elements.collectionFeedback.hidden = false;
}

function updateCompareAvailability() {
  const selectedDocuments = elements.compareSourcePicker.querySelectorAll('input[type="checkbox"]:checked');
  const question = elements.compareQuestion.value.trim();
  if (selectedDocuments.length > 4) {
    elements.compareFeedback.textContent = '最多可选择 4 份资料。';
    elements.compareFeedback.dataset.kind = 'error';
    elements.compareFeedback.hidden = false;
  } else if (elements.compareFeedback.dataset.kind === 'error') {
    elements.compareFeedback.hidden = true;
  }
  elements.compareButton.disabled = (
    comparisonBusy || selectedDocuments.length < 2 || selectedDocuments.length > 4 || !question
  );
}

function updateVersionCompareSelectionUI() {
  const oldDocument = loadedDocuments.find((item) => String(item.id) === String(versionOldDocumentId));
  const newDocument = loadedDocuments.find((item) => String(item.id) === String(versionNewDocumentId));
  elements.versionOldSelection.textContent = oldDocument?.title || '尚未选择';
  elements.versionNewSelection.textContent = newDocument?.title || '尚未选择';
  elements.versionCompareSubmit.disabled = versionComparisonBusy || !oldDocument || !newDocument;
  elements.openVersionCompareButton.textContent = versionCompareMode ? '退出版本选择' : '比较文档版本';
  elements.openVersionCompareButton.classList.toggle('button-green', !versionCompareMode);
  elements.openVersionCompareButton.classList.toggle('button-outline', versionCompareMode);
  elements.documentList.querySelectorAll('.document-row').forEach((row) => {
    const id = row.dataset.documentId;
    const oldButton = row.querySelector('[data-version-role="old"]');
    const newButton = row.querySelector('[data-version-role="new"]');
    if (oldButton) oldButton.setAttribute('aria-pressed', String(String(versionOldDocumentId) === id));
    if (newButton) newButton.setAttribute('aria-pressed', String(String(versionNewDocumentId) === id));
    const markers = row.querySelector('.version-role-markers');
    if (markers) {
      const roles = [];
      if (String(versionOldDocumentId) === id) roles.push('旧版');
      if (String(versionNewDocumentId) === id) roles.push('新版');
      markers.replaceChildren(...roles.map((role) => node('span', 'version-role-marker', role)));
    }
  });
}

function setOfflineBundleFeedback(message, kind = '') {
  elements.offlineBundleFeedback.textContent = message;
  elements.offlineBundleFeedback.dataset.kind = kind;
}

function setKnowledgeArchiveFeedback(message, kind = '') {
  elements.knowledgeArchiveFeedback.textContent = message;
  elements.knowledgeArchiveFeedback.dataset.kind = kind;
}

function setSourceCollectionTransferFeedback(message, kind = '') {
  elements.sourceCollectionTransferFeedback.textContent = message;
  elements.sourceCollectionTransferFeedback.dataset.kind = kind;
}

function clearSourceCollectionTransferDocuments() {
  elements.sourceCollectionTransferDocuments.hidden = true;
  elements.sourceCollectionTransferDocuments.replaceChildren();
}

function renderSourceCollectionTransferDocuments(documents) {
  const documentList = node('ul', 'offline-bundle-preview-list');
  documentList.style.maxHeight = '12rem';
  documentList.style.overflowY = 'auto';
  documentList.style.overflowX = 'hidden';
  documents.forEach((document) => {
    const item = node('li', 'offline-bundle-preview-item');
    const title = node('strong', '', document.title || document.filename || '未命名资料');
    title.style.minWidth = '0';
    title.style.overflowWrap = 'anywhere';
    const sources = [];
    if (document.source_path) sources.push(`路径：${document.source_path}`);
    if (document.source_url) sources.push(`网址：${document.source_url}`);
    if (!sources.length && document.filename) sources.push(`文件：${document.filename}`);
    const source = node('code', '', sources.join(' · ') || '来源未记录');
    source.style.minWidth = '0';
    source.style.maxWidth = '70%';
    item.append(title, source);
    documentList.append(item);
  });
  elements.sourceCollectionTransferDocuments.replaceChildren(
    node('h4', '', `恢复资料（${documents.length}）`),
    documentList,
  );
  elements.sourceCollectionTransferDocuments.hidden = documents.length === 0;
}

function selectedSourceCollectionDocumentIds() {
  return [...selectedDocumentIdsForTags]
    .filter((id) => loadedDocuments.some((document) => String(document.id) === id))
    .map(Number)
    .filter((id) => Number.isInteger(id) && id > 0);
}

function updateSourceCollectionTransferAvailability() {
  const selectedCount = selectedSourceCollectionDocumentIds().length;
  elements.sourceCollectionSelectionCount.textContent = String(selectedCount);
  elements.sourceCollectionTransferTarget.textContent = currentCollection;
  elements.sourceCollectionExportButton.disabled = sourceCollectionExportBusy || selectedCount === 0;
  elements.sourceCollectionImportButton.disabled = sourceCollectionImportBusy
    || !elements.sourceCollectionTransferFile.files?.length;
  elements.sourceCollectionSelectButton.disabled = sourceCollectionImportBusy;
  elements.sourceCollectionTransferFile.disabled = sourceCollectionImportBusy;
}

async function exportSourceCollectionSelection() {
  const documentIds = selectedSourceCollectionDocumentIds();
  if (!documentIds.length || sourceCollectionExportBusy) return;
  const collection = currentCollection;
  sourceCollectionExportBusy = true;
  updateSourceCollectionTransferAvailability();
  clearSourceCollectionTransferDocuments();
  setSourceCollectionTransferFeedback(`正在导出 ${documentIds.length} 份所选资料…`);
  try {
    const response = await fetch(`/api/collections/${encodeURIComponent(collection)}/archive/selected`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_ids: documentIds }),
    });
    if (!response.ok) {
      let message = `导出失败（${response.status}）`;
      try {
        const payload = await response.json();
        message = payload.detail || payload.error || message;
      } catch { /* Keep the HTTP status when the server did not return JSON. */ }
      throw new Error(message);
    }
    const archive = await response.blob();
    const link = node('a');
    link.href = URL.createObjectURL(archive);
    link.download = `所选资料-${collection}.zip`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    setSourceCollectionTransferFeedback(`已导出 ${documentIds.length} 份资料，可将传输文件导入其他知识库空间。`);
  } catch (error) {
    setSourceCollectionTransferFeedback(error.message, 'error');
  } finally {
    sourceCollectionExportBusy = false;
    updateSourceCollectionTransferAvailability();
  }
}

async function importSourceCollectionTransfer() {
  const file = elements.sourceCollectionTransferFile.files?.[0];
  if (!file || sourceCollectionImportBusy) return;
  const collection = currentCollection;
  sourceCollectionImportBusy = true;
  updateSourceCollectionTransferAvailability();
  clearSourceCollectionTransferDocuments();
  setSourceCollectionTransferFeedback(`正在将“${file.name}”导入“${collection}”…`);
  try {
    const payload = await request(`/api/collections/${encodeURIComponent(collection)}/archive`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/zip' },
      body: file,
    });
    if (collection === currentCollection) {
      await Promise.all([refreshDocuments(), refreshStatus(), refreshTableList()]);
    }
    const documents = Array.isArray(payload.documents) ? payload.documents : [];
    const documentCount = payload.document_count ?? payload.imported ?? documents.length;
    const tableCount = payload.table_count ?? 0;
    const detailNote = documentCount && !documents.length ? '（接口未返回资料明细）' : '';
    const sourceCollection = payload.source_collection || '未知资料集';
    setSourceCollectionTransferFeedback(`已从“${sourceCollection}”导入 ZIP 档案，恢复 ${documentCount} 份文档、${tableCount} 份表格到“${collection}”${detailNote}。`);
    renderSourceCollectionTransferDocuments(documents);
    elements.sourceCollectionTransferFile.value = '';
  } catch (error) {
    setSourceCollectionTransferFeedback(error.message, 'error');
  } finally {
    sourceCollectionImportBusy = false;
    updateSourceCollectionTransferAvailability();
  }
}

function updateKnowledgeArchiveAvailability() {
  elements.knowledgeArchiveExportButton.disabled = knowledgeArchiveExportBusy
    || (loadedDocuments.length === 0 && currentTables.length === 0);
  elements.knowledgeArchiveImportButton.disabled = knowledgeArchiveImportBusy || !elements.knowledgeArchiveFile.files?.length;
  elements.knowledgeArchiveSelectButton.disabled = knowledgeArchiveImportBusy;
  elements.knowledgeArchiveFile.disabled = knowledgeArchiveImportBusy;
  elements.knowledgeArchiveTarget.textContent = currentCollection;
  updateSourceCollectionTransferAvailability();
}

async function exportKnowledgeArchive() {
  if (knowledgeArchiveExportBusy) return;
  const collection = currentCollection;
  knowledgeArchiveExportBusy = true;
  updateKnowledgeArchiveAvailability();
  setKnowledgeArchiveFeedback(`正在生成“${collection}”的资料档案…`);
  try {
    const response = await fetch(`/api/collections/${encodeURIComponent(collection)}/archive`);
    if (!response.ok) {
      let message = `导出失败（${response.status}）`;
      try {
        const payload = await response.json();
        message = payload.detail || payload.error || message;
      } catch { /* Keep the HTTP status when the server did not return JSON. */ }
      throw new Error(message);
    }
    const archive = await response.blob();
    const link = node('a');
    link.href = URL.createObjectURL(archive);
    link.download = `资料档案-${collection}.zip`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    setKnowledgeArchiveFeedback(`已导出“${collection}”资料档案。`);
  } catch (error) {
    setKnowledgeArchiveFeedback(error.message, 'error');
  } finally {
    knowledgeArchiveExportBusy = false;
    updateKnowledgeArchiveAvailability();
  }
}

async function importKnowledgeArchive() {
  const file = elements.knowledgeArchiveFile.files?.[0];
  if (!file || knowledgeArchiveImportBusy) return;
  const collection = currentCollection;
  knowledgeArchiveImportBusy = true;
  updateKnowledgeArchiveAvailability();
  setKnowledgeArchiveFeedback(`正在将“${file.name}”导入“${collection}”…`);
  try {
    const payload = await request(`/api/collections/${encodeURIComponent(collection)}/archive`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/zip' },
      body: file,
    });
    if (collection === currentCollection) {
      await Promise.all([refreshDocuments(), refreshStatus(), refreshTableList()]);
    }
    const documentCount = payload.document_count ?? payload.documents?.length ?? 0;
    const tableCount = payload.table_count ?? 0;
    setKnowledgeArchiveFeedback(`已导入资料档案，恢复 ${documentCount} 份文档、${tableCount} 份表格到“${collection}”。`);
    elements.knowledgeArchiveFile.value = '';
  } catch (error) {
    setKnowledgeArchiveFeedback(error.message, 'error');
  } finally {
    knowledgeArchiveImportBusy = false;
    updateKnowledgeArchiveAvailability();
  }
}

function renderOfflineBundlePreview(payload) {
  const documents = Array.isArray(payload.documents) ? payload.documents : [];
  const bookmarks = Array.isArray(payload.bookmarks) ? payload.bookmarks : [];
  const externalLinks = Array.isArray(payload.external_links) ? payload.external_links : [];
  const summary = node('p', 'offline-bundle-summary',
    `包含 ${documents.length} 份文档、${bookmarks.length} 条已保存问答`);
  const documentList = node('ul', 'offline-bundle-preview-list');
  if (documents.length) {
    documents.forEach((document) => {
      const item = node('li', 'offline-bundle-preview-item');
      const title = node('strong', '', document.title || document.source_name || '未命名文档');
      const location = node('span', '', `${document.passages?.length || 0} 个原文片段${document.source_available === false ? ' · 原文件不可用，使用已索引正文' : ''}`);
      item.append(title, location);
      documentList.append(item);
    });
  } else {
    documentList.append(node('li', '', '当前资料集没有可打包的文档。'));
  }
  const bookmarkHeading = node('h4', '', '已保存问答');
  const bookmarkList = node('ul', 'offline-bundle-preview-list');
  if (bookmarks.length) {
    bookmarks.forEach((bookmark) => {
      const item = node('li', 'offline-bundle-preview-item', bookmark.question || '未命名问题');
      bookmarkList.append(item);
    });
  } else {
    bookmarkList.append(node('li', '', '没有已保存问答。'));
  }
  const externalHeading = node('h4', '', '无法离线访问的外部链接');
  const externalList = node('ul', 'offline-bundle-preview-list');
  if (externalLinks.length) {
    externalLinks.forEach((link) => {
      const item = node('li', 'offline-bundle-preview-item');
      const externalUrl = typeof link === 'string' ? link : (link.url || '');
      const label = node('span', '', typeof link === 'string' ? link : (link.label || externalUrl || '外部链接'));
      const url = node('code', '', externalUrl);
      item.append(label, url);
      externalList.append(item);
    });
  } else {
    externalList.append(node('li', '', '没有检测到外部链接。'));
  }
  elements.offlineBundlePreview.replaceChildren(summary, node('h4', '', '文档目录'), documentList, bookmarkHeading, bookmarkList, externalHeading, externalList);
  elements.offlineBundlePreview.hidden = false;
}

async function previewOfflineBundle() {
  elements.offlineBundlePreviewButton.disabled = true;
  setOfflineBundleFeedback('正在读取离线包内容…');
  try {
    const payload = await request(`/api/collections/${encodeURIComponent(currentCollection)}/offline-bundle/preview`);
    renderOfflineBundlePreview(payload);
    setOfflineBundleFeedback('预览已更新。');
  } catch (error) {
    setOfflineBundleFeedback(error.message, 'error');
  } finally {
    elements.offlineBundlePreviewButton.disabled = loadedDocuments.length === 0;
  }
}

async function exportOfflineBundle() {
  setButtonBusy(elements.offlineBundleExportButton, true, '正在生成…');
  elements.offlineBundlePreviewButton.disabled = true;
  setOfflineBundleFeedback('正在生成离线阅读站点和 ZIP 压缩包…');
  try {
    const payload = await request(`/api/collections/${encodeURIComponent(currentCollection)}/offline-bundle`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    });
    const entrypointUrl = payload.entrypoint_url || `${payload.download_url}?kind=entrypoint`;
    const archiveUrl = payload.archive_url || `${payload.download_url}?kind=archive`;
    elements.offlineBundleEntrypointLink.href = entrypointUrl;
    elements.offlineBundleArchiveLink.href = archiveUrl;
    elements.offlineBundleEntrypointLink.hidden = false;
    elements.offlineBundleArchiveLink.hidden = false;
    const entrypointPath = payload.entrypoint ? `入口文件：${payload.entrypoint}。关闭服务后可直接用浏览器打开此文件。` : '关闭服务后可直接用浏览器打开入口文件。';
    setOfflineBundleFeedback(`已生成 ${payload.document_count ?? loadedDocuments.length} 份文档的离线阅读包。${entrypointPath}`);
    if (payload.documents || payload.bookmarks) renderOfflineBundlePreview(payload);
  } catch (error) {
    setOfflineBundleFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.offlineBundleExportButton, false, '生成离线包');
    elements.offlineBundlePreviewButton.disabled = loadedDocuments.length === 0;
  }
}

function parseDocumentTags(value) {
  return [...new Set(String(value || '').split(/[,，]/).map((tag) => tag.trim()).filter(Boolean))];
}

function updateSelectedDocumentCount() {
  const count = [...selectedDocumentIdsForTags].filter((id) => loadedDocuments.some((document) => String(document.id) === id)).length;
  elements.selectedDocumentCount.textContent = `已选 ${count} 份资料`;
  elements.applyBatchDocumentTags.disabled = count === 0;
  updateSourceCollectionTransferAvailability();
}

async function saveDocumentTags(documentId, tags, collection, revision) {
  if (collection !== currentCollection || revision !== collectionRevision) return false;
  await request(`/api/documents/${encodeURIComponent(documentId)}/tags?collection=${encodeURIComponent(collection)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tags }),
  });
  return collection === currentCollection && revision === collectionRevision;
}

function renderDocumentTags(document, collection, revision) {
  const controls = node('div', 'document-tag-editor');
  const currentTags = Array.isArray(document.tags) ? document.tags : [];
  const chips = node('div', 'document-tag-list');
  if (!currentTags.length) chips.append(node('span', 'document-tags-empty', '暂无标签'));
  currentTags.forEach((tag) => {
    const chip = node('span', 'document-tag-chip');
    chip.append(node('span', '', tag));
    const remove = node('button', 'document-tag-remove', '×');
    remove.type = 'button';
    remove.setAttribute('aria-label', `从“${document.title}”删除标签“${tag}”`);
    remove.addEventListener('click', async () => {
      remove.disabled = true;
      try {
        if (await saveDocumentTags(document.id, currentTags.filter((item) => item !== tag), collection, revision)) {
          await refreshDocuments();
          showCollectionFeedback(`已从“${document.title}”删除标签“${tag}”。`);
        }
      } catch (error) {
        showCollectionFeedback(error.message, 'error');
        remove.disabled = false;
      }
    });
    chip.append(remove);
    chips.append(chip);
  });
  const addForm = node('form', 'document-tag-add-form');
  const input = node('input', 'document-tag-input');
  input.type = 'text';
  input.maxLength = 420;
  input.placeholder = '添加标签，可用逗号分隔';
  input.setAttribute('aria-label', `为“${document.title}”添加标签`);
  const add = node('button', 'button button-outline document-tag-add', '添加');
  add.type = 'submit';
  addForm.append(input, add);
  addForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const additions = parseDocumentTags(input.value);
    if (!additions.length) return;
    const tags = parseDocumentTags([...currentTags, ...additions].join(','));
    add.disabled = true;
    try {
      if (await saveDocumentTags(document.id, tags, collection, revision)) {
        await refreshDocuments();
        showCollectionFeedback(`已更新“${document.title}”的标签。`);
      }
    } catch (error) {
      showCollectionFeedback(error.message, 'error');
      add.disabled = false;
    }
  });
  controls.append(chips, addForm);
  return controls;
}

function renderDocumentList(documents) {
  const query = elements.documentCatalogSearch.value.trim().toLocaleLowerCase();
  const matchingDocuments = documents.filter((document) =>
    String(document.title || '').toLocaleLowerCase().includes(query));
  elements.documentCatalogCount.textContent = query
    ? `显示 ${matchingDocuments.length}/${documents.length} 份资料`
    : `共 ${documents.length} 份资料`;
  elements.exportDocumentCatalogButton.disabled = documents.length === 0;
  elements.offlineBundlePreviewButton.disabled = documents.length === 0;
  elements.offlineBundleExportButton.disabled = documents.length === 0;
  updateKnowledgeArchiveAvailability();
  const availableIds = new Set(documents.map((document) => String(document.id)));
  selectedDocumentIdsForTags.forEach((id) => { if (!availableIds.has(id)) selectedDocumentIdsForTags.delete(id); });
  updateSelectedDocumentCount();
  if (!documents.length) {
    showEmpty(elements.documentList, '此知识库空间暂无资料', '选择文件或输入本机路径，将资料导入此空间后即可搜索和提问。');
    updateVersionCompareSelectionUI();
    return;
  }
  if (!matchingDocuments.length) {
    showEmpty(elements.documentList, '没有匹配的资料', '请尝试其他标题关键词。');
    updateVersionCompareSelectionUI();
    return;
  }
  const documentCollection = currentCollection;
  const documentRevision = collectionRevision;
  elements.documentList.replaceChildren(...matchingDocuments.map((document) => {
    const row = node('div', 'document-row');
    row.dataset.documentId = String(document.id);
    const detail = node('div', 'document-detail');
    const titleRow = node('div', 'document-title-row');
    const selectLabel = node('label', 'document-select-label');
    const select = node('input', 'document-select');
    select.type = 'checkbox';
    select.checked = selectedDocumentIdsForTags.has(String(document.id));
    select.setAttribute('aria-label', `选择“${document.title}”用于批量操作或资料传输`);
    select.addEventListener('change', () => {
      if (select.checked) selectedDocumentIdsForTags.add(String(document.id));
      else selectedDocumentIdsForTags.delete(String(document.id));
      updateSelectedDocumentCount();
    });
    selectLabel.append(select);
    titleRow.append(selectLabel, node('span', 'document-title', document.title), node('span', 'version-role-markers'));
    detail.append(titleRow);
    detail.append(renderDocumentTags(document, documentCollection, documentRevision));
    if (document.summary) detail.append(node('span', 'document-summary', document.summary));
    const metadata = document.metadata || {};
    if (metadata.obsidian) {
      const mapping = [];
      if (metadata.folder) mapping.push(`文件夹：${metadata.folder}`);
      if (metadata.tags?.length) mapping.push(`标签：${metadata.tags.map((tag) => `#${tag}`).join(' ')}`);
      if (mapping.length) detail.append(node('span', 'document-metadata obsidian-document-metadata', mapping.join(' · ')));
    }
    if (document.source_url) {
      const source = node('a', 'document-source-link', `来源：${document.source_location || '查看原文'}`);
      source.href = document.source_url;
      source.target = '_blank';
      source.rel = 'noopener noreferrer';
      detail.append(source);
    }
    const passageCount = Number(document.passages ?? 0);
    detail.append(node('span', 'document-passage-count', `${passageCount} 个原文片段`));
    if (document.source_id !== null && document.source_id !== undefined) {
      const preview = node('button', 'text-button document-preview', '预览来源');
      preview.type = 'button';
      preview.addEventListener('click', () => {
        if (documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
        openSourcePreview({
          id: document.source_id,
          title: document.title,
          document: document.title,
          excerpt: document.summary,
          location: document.source_location,
          document_id: document.id,
          file_type: document.file_type,
        }, documentCollection);
      });
      detail.append(preview);
    }
    if (document.file_type === 'pdf') {
      const pageSummary = Number.isInteger(document.page_count)
        ? `可搜索 ${document.searchable_pages || 0}/${document.page_count} 页 · OCR ${document.ocr_pages || 0} 页`
        : `页数待识别 · 可搜索 ${document.searchable_pages || 0} 页`;
      detail.append(node('span', 'document-page-count', pageSummary));
    }
    if (document.path) detail.append(node('span', 'document-metadata', document.path));
    const actions = node('span', 'document-actions');
    const roleActions = node('span', 'version-role-actions');
    [['old', '设为旧版'], ['new', '设为新版']].forEach(([role, label]) => {
      const choose = node('button', 'button button-outline version-role-button', label);
      choose.type = 'button';
      choose.dataset.versionRole = role;
      choose.hidden = !versionCompareMode;
      choose.addEventListener('click', () => {
        if (role === 'old') versionOldDocumentId = document.id;
        else versionNewDocumentId = document.id;
        updateVersionCompareSelectionUI();
      });
      roleActions.append(choose);
    });
    actions.append(roleActions);
    const replacementType = String(document.file_type || '').toLowerCase().replace(/^\./, '');
    const replacementAccept = replacementType === 'pdf'
      ? '.pdf,application/pdf'
      : ['md', 'markdown'].includes(replacementType)
        ? '.md,.markdown,text/markdown,text/plain'
        : replacementType === 'txt'
          ? '.txt,text/plain'
          : '';
    if (replacementAccept) {
      const replaceButton = node('button', 'button button-outline document-replace', '更新文件');
      replaceButton.type = 'button';
      const replaceInput = node('input');
      replaceInput.type = 'file';
      replaceInput.accept = replacementAccept;
      replaceInput.hidden = true;
      replaceButton.addEventListener('click', () => {
        if (documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
        replaceInput.value = '';
        replaceInput.click();
      });
      replaceInput.addEventListener('change', async () => {
        const file = replaceInput.files?.[0];
        if (!file || documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
        replaceInput.value = '';
        replaceButton.disabled = true;
        showCollectionFeedback(`已选择“${file.name}”，正在更新“${document.title}”…`);
        const formData = new FormData();
        formData.append('file', file);
        try {
          const result = await request(`/api/documents/${encodeURIComponent(document.id)}/replace?collection=${encodeURIComponent(documentCollection)}&ocr=${elements.ocrEnabled.checked}`, {
            method: 'POST',
            body: formData,
          });
          if (documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
          await Promise.all([refreshDocuments(), refreshStatus()]);
          showCollectionFeedback(`已用“${result.filename || file.name}”更新“${result.title || document.title}”：导入 ${result.imported ?? 1} 份资料，索引 ${result.passages ?? 0} 个片段。`);
        } catch (error) {
          if (documentCollection === currentCollection && documentRevision === collectionRevision) {
            showCollectionFeedback(`使用“${file.name}”更新“${document.title}”失败：${error.message}`, 'error');
          }
        } finally {
          if (documentCollection === currentCollection && documentRevision === collectionRevision) {
            replaceButton.disabled = false;
          }
        }
      });
      actions.append(replaceButton, replaceInput);
    }
    const destinations = availableCollections.filter((item) => item.name !== documentCollection);
    if (destinations.length) {
      const moveControls = node('span', 'document-move-controls');
      const destination = node('select', 'document-destination');
      destination.setAttribute('aria-label', `将“${document.title}”移动到知识库空间`);
      const prompt = node('option', '', '移动到…');
      prompt.value = '';
      destination.append(prompt, ...destinations.map((item) => {
        const option = node('option', '', item.name);
        option.value = item.name;
        return option;
      }));
      const move = node('button', 'button button-outline document-move', '移动');
      move.type = 'button';
      move.disabled = true;
      destination.addEventListener('change', () => { move.disabled = !destination.value; });
      move.addEventListener('click', async () => {
        const destinationCollection = destination.value;
        if (!destinationCollection || documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
        move.disabled = true;
        try {
          await request('/api/documents/move', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              path: document.path || document.title,
              collection: documentCollection,
              destination_collection: destinationCollection,
            }),
          });
          if (documentCollection === currentCollection && documentRevision === collectionRevision) {
            await Promise.all([refreshDocuments(), refreshStatus()]);
            showCollectionFeedback(`已将“${document.title}”移动到“${destinationCollection}”。`);
          }
        } catch (error) {
          if (documentCollection === currentCollection && documentRevision === collectionRevision) showCollectionFeedback(error.message, 'error');
          move.disabled = false;
        }
      });
      moveControls.append(destination, move);
      actions.append(moveControls);
    }
    const reindex = node('button', 'button button-outline document-reindex', '刷新来源');
    reindex.type = 'button';
    reindex.addEventListener('click', async () => {
      if (documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
      reindex.disabled = true;
      reindex.textContent = '正在刷新…';
      showCollectionFeedback(`正在刷新来源“${document.title}”…`);
      try {
        const result = await request(`/api/documents/${encodeURIComponent(document.id)}/reindex`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ collection: documentCollection }),
        });
        if (documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
        const refreshResults = await Promise.allSettled([refreshDocuments(), refreshStatus()]);
        if (documentCollection !== currentCollection || documentRevision !== collectionRevision) return;
        const errors = result.errors || [];
        const refreshFailed = result.success === false || errors.length > 0;
        if (refreshFailed) {
          const detail = result.error || errors[0]?.error || '刷新未能完成。';
          showCollectionFeedback(`刷新来源“${document.title}”失败，原有内容仍可检索。${detail}`, 'error');
        } else {
          const chunks = Number.isFinite(Number(result.chunks))
            ? Number(result.chunks)
            : Number(result.document?.passages ?? 0);
          showCollectionFeedback(`已刷新来源“${result.document?.title || document.title}”，共 ${chunks} 个片段。`);
        }
        if (refreshResults[0].status === 'rejected') {
          showCollectionFeedback(refreshFailed
            ? '来源刷新失败，原有索引已保留，来源列表更新失败，请重新加载资料列表。'
            : '来源已刷新，但来源列表更新失败，请重新加载资料列表。', 'error');
        } else if (refreshResults[1].status === 'rejected') {
          showCollectionFeedback(refreshFailed
            ? '来源刷新失败，原有索引已保留，资料列表已更新，但状态统计更新失败。'
            : '来源已刷新，资料列表已更新，但状态统计更新失败。', 'error');
        }
      } catch (error) {
        if (documentCollection === currentCollection && documentRevision === collectionRevision) {
          showCollectionFeedback(`刷新来源“${document.title}”失败，原有内容仍可检索。请检查文件是否可用后重试：${error.message}`, 'error');
        }
      } finally {
        if (documentCollection === currentCollection && documentRevision === collectionRevision) {
          reindex.textContent = '刷新来源';
          reindex.disabled = false;
        }
      }
    });
    actions.append(reindex);
    if (document.file_type === 'pdf' && (!Number.isInteger(document.page_count) || (document.searchable_pages || 0) < document.page_count)) {
      const recognize = node('button', 'button button-outline document-recognize', '识别扫描页');
      recognize.type = 'button';
      recognize.addEventListener('click', () => {
        elements.folderPath.value = document.path;
        elements.uploadFile.value = '';
        elements.ocrEnabled.checked = true;
        elements.importKind.value = 'documents';
        elements.importKind.dispatchEvent(new Event('change'));
        elements.importForm.requestSubmit();
      });
      actions.append(recognize);
    }
    const remove = node('button', 'button button-outline document-remove', '移除');
    remove.type = 'button';
    remove.addEventListener('click', async () => {
      if (!window.confirm(`确定从“${documentCollection}”中移除“${document.title}”吗？`)) return;
      remove.disabled = true;
      try {
        await request(`/api/documents?collection=${encodeURIComponent(documentCollection)}&path=${encodeURIComponent(document.path || document.title)}`, { method: 'DELETE' });
        if (documentCollection === currentCollection) {
          await refreshDocuments();
          await refreshStatus();
        }
      } catch (error) {
        if (documentCollection === currentCollection) showCollectionFeedback(error.message, 'error');
        remove.disabled = false;
      }
    });
    actions.append(remove);
    row.append(detail, actions);
    return row;
  }));
  updateVersionCompareSelectionUI();
}

elements.documentCatalogSearch.addEventListener('input', () => renderDocumentList(loadedDocuments));
elements.applyBatchDocumentTags.addEventListener('click', async () => {
  const ids = [...selectedDocumentIdsForTags].filter((id) => loadedDocuments.some((document) => String(document.id) === id));
  if (!ids.length) return;
  const tags = parseDocumentTags(elements.batchDocumentTags.value);
  const collection = currentCollection;
  const revision = collectionRevision;
  elements.applyBatchDocumentTags.disabled = true;
  try {
    await request(`/api/documents/tags/batch?collection=${encodeURIComponent(collection)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_ids: ids.map(Number), tags }),
    });
    if (collection !== currentCollection || revision !== collectionRevision) return;
    selectedDocumentIdsForTags.clear();
    elements.batchDocumentTags.value = '';
    await refreshDocuments();
    showCollectionFeedback(`已为 ${ids.length} 份资料设置标签。`);
  } catch (error) {
    if (collection === currentCollection && revision === collectionRevision) {
      await refreshDocuments();
      showCollectionFeedback(error.message, 'error');
    }
  } finally {
    updateSelectedDocumentCount();
  }
});
elements.exportDocumentCatalogButton.addEventListener('click', () => {
  if (!loadedDocuments.length) return;
  const link = node('a');
  link.href = `/api/documents/catalog/export?collection=${encodeURIComponent(currentCollection)}`;
  document.body.append(link);
  link.click();
  link.remove();
});

elements.offlineBundlePreviewButton.addEventListener('click', () => {
  void previewOfflineBundle();
});
elements.offlineBundleExportButton.addEventListener('click', () => {
  void exportOfflineBundle();
});
elements.knowledgeArchiveExportButton.addEventListener('click', () => {
  void exportKnowledgeArchive();
});
elements.knowledgeArchiveSelectButton.addEventListener('click', () => {
  elements.knowledgeArchiveFile.click();
});
elements.knowledgeArchiveFile.addEventListener('change', () => {
  updateKnowledgeArchiveAvailability();
  const file = elements.knowledgeArchiveFile.files?.[0];
  setKnowledgeArchiveFeedback(file ? `已选择“${file.name}”，将导入“${currentCollection}”。` : '');
});
elements.knowledgeArchiveImportButton.addEventListener('click', () => {
  void importKnowledgeArchive();
});
elements.sourceCollectionExportButton.addEventListener('click', () => {
  void exportSourceCollectionSelection();
});
elements.sourceCollectionSelectButton.addEventListener('click', () => {
  elements.sourceCollectionTransferFile.click();
});
elements.sourceCollectionTransferFile.addEventListener('change', () => {
  updateSourceCollectionTransferAvailability();
  clearSourceCollectionTransferDocuments();
  const file = elements.sourceCollectionTransferFile.files?.[0];
  setSourceCollectionTransferFeedback(file ? `已选择“${file.name}”，将导入“${currentCollection}”。` : '');
});
elements.sourceCollectionImportButton.addEventListener('click', () => {
  void importSourceCollectionTransfer();
});

function versionStatusLabel(status) {
  return ({ added: '新增', removed: '删除', changed: '修改', unchanged: '无变化' })[status] || '变化';
}

function versionSourceLink(side, label) {
  if (!side?.url) return null;
  const link = node('a', 'version-source-link', label);
  link.href = side.url;
  link.target = '_blank';
  link.rel = 'noreferrer';
  return link;
}

function renderVersionComparison(comparison) {
  currentVersionComparison = comparison;
  currentVersionComparisonMarkdown = comparison.markdown || '';
  const documents = comparison.documents || {};
  const oldTitle = documents.a?.title || '旧版文档';
  const newTitle = documents.b?.title || '新版文档';
  elements.versionComparisonDocuments.textContent = `旧版：${oldTitle}　→　新版：${newTitle}`;
  const changedCount = (comparison.sections || []).filter((section) => section.status !== 'unchanged').length;
  elements.versionComparisonSummary.textContent = comparison.has_changes
    ? `发现 ${changedCount} 个有变化的章节。标记仅表示抽取文本差异，版式变化不代表业务结论。`
    : '两版文档没有文本变化。';
  delete elements.versionComparisonSummary.dataset.kind;
  elements.versionDownloadMarkdown.disabled = !currentVersionComparisonMarkdown;

  const sections = comparison.sections || [];
  const visibleSections = elements.versionOnlyChanges.checked
    ? sections.filter((section) => section.status !== 'unchanged')
    : sections;
  if (!visibleSections.length) {
    elements.versionSectionToc.replaceChildren();
    showEmpty(
      elements.versionSectionList,
      comparison.has_changes ? '没有可显示的章节' : '两版文档没有文本变化',
      elements.versionOnlyChanges.checked ? '关闭“只看变化”即可查看两版全文。' : '文档章节内容一致。',
    );
    return;
  }

  const tocItems = [];
  const sectionCards = [];
  visibleSections.forEach((section) => {
    const originalIndex = sections.indexOf(section);
    const sectionId = `version-section-${originalIndex}`;
    const tocLink = node('a', 'version-section-toc-link');
    tocLink.href = `#${sectionId}`;
    tocLink.append(
      node('span', 'version-section-toc-title', section.title || `第 ${originalIndex + 1} 节`),
      node('span', `version-status version-status-${section.status}`, versionStatusLabel(section.status)),
    );
    tocItems.push(tocLink);

    const card = node('article', `version-section-card version-section-${section.status}`);
    card.id = sectionId;
    const heading = node('div', 'version-section-heading');
    heading.append(
      node('h3', '', section.title || `第 ${originalIndex + 1} 节`),
      node('span', `version-status version-status-${section.status}`, versionStatusLabel(section.status)),
    );
    card.append(heading);

    const originals = node('div', 'version-originals');
    [['a', '旧版', section.a], ['b', '新版', section.b]].forEach(([sideKey, side]) => {
      const column = node('section', `version-original version-original-${sideKey}`);
      const columnHeading = node('div', 'version-original-heading');
      columnHeading.append(node('strong', '', sideKey === 'a' ? oldTitle : newTitle));
      if (side?.location) columnHeading.append(node('span', '', formatLocation(side.location)));
      column.append(columnHeading, node('pre', 'version-original-text', side?.text || '（此版本没有本章节）'));
      const sourceLink = versionSourceLink(side, sideKey === 'a' ? '打开旧版来源位置' : '打开新版来源位置');
      if (sourceLink) column.append(sourceLink);
      originals.append(column);
    });
    card.append(originals);

    if (section.changes?.length) {
      const changes = node('div', 'version-changes');
      changes.append(node('h4', '', '具体变化'));
      section.changes.forEach((change) => {
        const changeKind = change.kind || '修改';
        const changeCard = node('article', `version-change version-change-${changeKind}`);
        changeCard.append(node('span', 'version-change-kind', changeKind));
        const pieces = node('div', 'version-change-pieces');
        if (change.before) {
          const before = node('div', 'version-change-piece version-change-before');
          before.append(node('strong', '', '旧版原文'), node('p', '', change.before));
          const link = versionSourceLink({ ...section.a, url: change.before_url || section.a?.url }, '打开旧版来源位置');
          if (link) before.append(link);
          pieces.append(before);
        }
        if (change.after) {
          const after = node('div', 'version-change-piece version-change-after');
          after.append(node('strong', '', '新版原文'), node('p', '', change.after));
          const link = versionSourceLink({ ...section.b, url: change.after_url || section.b?.url }, '打开新版来源位置');
          if (link) after.append(link);
          pieces.append(after);
        }
        changeCard.append(pieces);
        changes.append(changeCard);
      });
      card.append(changes);
    }
    sectionCards.push(card);
  });
  elements.versionSectionToc.replaceChildren(...tocItems);
  elements.versionSectionList.replaceChildren(...sectionCards);
}

function comparisonDimensions() {
  return [...elements.compareDimensions.querySelectorAll('.compare-dimension-input')]
    .map((input) => input.value.trim())
    .filter(Boolean);
}

function addComparisonDimension(value = '') {
  const row = node('div', 'compare-dimension-row');
  const input = node('input', 'compare-dimension-input');
  input.type = 'text';
  input.maxLength = 100;
  input.placeholder = '例如：价格';
  input.value = value;
  input.setAttribute('aria-label', '比较维度');
  const remove = node('button', 'text-button compare-remove-dimension', '删除');
  remove.type = 'button';
  remove.setAttribute('aria-label', value ? `删除比较维度：${value}` : '删除比较维度');
  remove.addEventListener('click', () => row.remove());
  row.append(input, remove);
  elements.compareDimensions.append(row);
  if (!value) input.focus();
}

function showComparisonFeedback(message, kind = 'success') {
  elements.compareFeedback.textContent = message;
  elements.compareFeedback.dataset.kind = kind;
  elements.compareFeedback.hidden = !message;
}

function comparisonMatrixPath(id = '') {
  const base = '/api/comparison-matrices';
  return id ? `${base}/${encodeURIComponent(id)}` : base;
}

async function refreshComparisonMatrices(preferredId = currentComparisonMatrix?.id) {
  const collection = currentCollection;
  const requestNumber = ++comparisonMatrixListRequest;
  elements.comparisonMatrixList.replaceChildren(node('p', 'faq-muted', '正在加载已保存的比较表…'));
  const payload = await request(`${comparisonMatrixPath()}?collection=${encodeURIComponent(collection)}`);
  if (collection !== currentCollection || requestNumber !== comparisonMatrixListRequest) return;
  const matrices = payload.matrices || [];
  if (!matrices.length) {
    elements.comparisonMatrixList.replaceChildren(node('p', 'faq-muted', '此资料集中还没有已保存的比较表。'));
    return;
  }
  elements.comparisonMatrixList.replaceChildren(...matrices.map((matrix) => {
    const item = node('button', 'comparison-matrix-item');
    item.type = 'button';
    item.classList.toggle('is-selected', matrix.id === preferredId);
    const documentCount = (matrix.documents || []).length;
    const detail = `${documentCount} 份资料 · ${(matrix.dimensions || []).length} 个维度`;
    item.append(node('strong', '', matrix.title || matrix.question || '未命名比较表'));
    item.append(node('span', '', detail));
    item.addEventListener('click', () => openComparisonMatrix(matrix.id));
    return item;
  }));
}

function comparisonOriginLabel(origin) {
  return ({ source: '来源支持', evidence: '仅检索依据', missing: '未找到', personal: '个人补充' })[origin] || '未找到';
}

function renderComparisonMatrix(matrix, draftValues = new Map()) {
  const matrixCollection = currentCollection;
  const table = node('table', 'source-comparison-grid');
  const head = node('thead');
  const header = node('tr');
  header.append(node('th', '', '比较维度'));
  (matrix.documents || []).forEach((item) => header.append(node('th', '', item.title)));
  head.append(header);
  const body = node('tbody');
  (matrix.rows || []).forEach((row, dimensionIndex) => {
    const rowElement = node('tr');
    rowElement.append(node('th', '', row.dimension));
    row.cells.forEach((cell) => {
      const tableCell = node('td', 'source-comparison-cell comparison-matrix-cell');
      const origin = cell.origin || (cell.has_evidence ? 'source' : 'missing');
      tableCell.append(node('span', `comparison-origin comparison-origin-${origin}`, comparisonOriginLabel(origin)));
      const answer = node('textarea', 'comparison-cell-input');
      answer.rows = 3;
      answer.maxLength = 10000;
      const cellKey = `${dimensionIndex}:${cell.document_id}`;
      answer.value = draftValues.get(cellKey) ?? cell.answer ?? '';
      answer.dataset.cellKey = cellKey;
      answer.placeholder = origin === 'missing' ? '未找到，可补充个人判断' : '填写比较结论';
      answer.setAttribute('aria-label', `${row.dimension} · ${cell.document_title || '资料'} 的比较结论`);
      const save = node('button', 'button button-outline comparison-cell-save', '保存此格');
      save.type = 'button';
      save.addEventListener('click', async () => {
        save.disabled = true;
        save.textContent = '正在保存…';
        try {
          const updated = await request(`${comparisonMatrixPath(matrix.id)}/cells`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              collection: matrixCollection,
              dimension_index: dimensionIndex,
              document_id: cell.document_id,
              value: answer.value,
            }),
          });
          if (matrixCollection !== currentCollection || currentComparisonMatrix?.id !== matrix.id) return;
          const drafts = new Map(
            [...elements.sourceComparisonTable.querySelectorAll('.comparison-cell-input')]
              .map((input) => [input.dataset.cellKey, input.value]),
          );
          drafts.delete(cellKey);
          currentComparisonMatrix = updated;
          elements.compareMode.textContent = updated.mode === 'llm' ? '已配置模型生成' : '检索证据';
          elements.compareMode.dataset.mode = updated.mode === 'llm' ? 'llm' : 'extractive';
          elements.compareNotice.hidden = !updated.notice;
          elements.compareNotice.textContent = updated.notice || '';
          renderComparisonMatrix(updated, drafts);
          await refreshComparisonMatrices(updated.id);
          showComparisonFeedback('此格已保存。手动填写的内容会标记为个人补充。');
        } catch (error) {
          showComparisonFeedback(error.message, 'error');
          save.disabled = false;
          save.textContent = '保存此格';
        }
      });
      tableCell.append(answer, save);
      if (cell.sources?.length) {
        const sources = node('div', 'source-comparison-citations');
        if (origin === 'personal') {
          sources.append(node('p', 'comparison-reference-note', '原生成依据，仅供参考，不代表个人补充有原文支持。'));
        }
        sources.append(...cell.sources.map((source, index) => makeSourceCard(source, true, `依据 ${index + 1}`)));
        tableCell.append(sources);
      }
      rowElement.append(tableCell);
    });
    body.append(rowElement);
  });
  table.append(head, body);
  const scroll = node('div', 'source-comparison-scroll');
  scroll.append(table);
  elements.sourceComparisonTable.replaceChildren(scroll);
}

function selectComparisonInputs(matrix) {
  const wanted = new Set((matrix.documents || []).map((document) => String(document.id)));
  elements.compareSourcePicker.querySelectorAll('input[type="checkbox"]').forEach((input) => {
    input.checked = wanted.has(input.value);
  });
  elements.compareQuestion.value = matrix.question || '';
  elements.compareDimensions.replaceChildren();
  (matrix.dimensions || []).forEach((dimension) => addComparisonDimension(dimension));
  updateCompareAvailability();
}

async function openComparisonMatrix(id) {
  const collection = currentCollection;
  const requestNumber = ++comparisonMatrixOpenRequest;
  showComparisonFeedback('正在打开比较表…');
  try {
    const matrix = await request(`${comparisonMatrixPath(id)}?collection=${encodeURIComponent(collection)}`);
    if (collection !== currentCollection || requestNumber !== comparisonMatrixOpenRequest) return;
    currentComparisonMatrix = matrix;
    selectComparisonInputs(matrix);
    elements.comparisonResult.hidden = false;
    elements.compareMode.textContent = matrix.mode === 'llm' ? '已配置模型生成' : '检索证据';
    elements.compareMode.dataset.mode = matrix.mode === 'llm' ? 'llm' : 'extractive';
    elements.compareNotice.hidden = !matrix.notice;
    elements.compareNotice.textContent = matrix.notice || '';
    elements.downloadComparisonMarkdown.disabled = false;
    elements.downloadComparisonCsv.disabled = false;
    renderComparisonMatrix(matrix);
    await refreshComparisonMatrices(matrix.id);
    if (collection !== currentCollection || requestNumber !== comparisonMatrixOpenRequest) return;
    showComparisonFeedback('已打开已保存的比较表，可编辑单格并保存。');
  } catch (error) {
    if (collection !== currentCollection || requestNumber !== comparisonMatrixOpenRequest) return;
    showComparisonFeedback(error.message, 'error');
  }
}

function downloadComparison(format) {
  if (!currentComparisonMatrix) return;
  const link = node('a');
  link.href = `${comparisonMatrixPath(currentComparisonMatrix.id)}/export?format=${encodeURIComponent(format)}&collection=${encodeURIComponent(currentCollection)}`;
  link.download = `资料比较表-${currentComparisonMatrix.id}.${format === 'markdown' ? 'md' : 'csv'}`;
  document.body.append(link);
  link.click();
  link.remove();
}

async function refreshDocuments() {
  const collection = currentCollection;
  const revision = collectionRevision;
  const requestVersion = ++documentRequestVersion;
  const previousIds = new Set(
    [...elements.compareSourcePicker.querySelectorAll('input[type="checkbox"]:checked')]
      .map((input) => input.value),
  );
  const [payload, tagPayload] = await Promise.all([
    request(`/api/documents?collection=${encodeURIComponent(collection)}`),
    request(`/api/document-tags?collection=${encodeURIComponent(collection)}`).catch(() => ({ tags: [] })),
  ]);
  if (collection !== currentCollection || revision !== collectionRevision || requestVersion !== documentRequestVersion) return;
  const documents = payload.documents || [];
  renderDocumentTagFilters(tagPayload.tags || []);
  loadedDocuments = documents;
  window.questionSourceFilters.setDocuments(documents, collection);
  const availableIds = new Set(documents.map((document) => String(document.id)));
  if (!availableIds.has(String(versionOldDocumentId))) versionOldDocumentId = null;
  if (!availableIds.has(String(versionNewDocumentId))) versionNewDocumentId = null;
  if (!documents.length) {
    showEmpty(elements.compareSourcePicker, '暂无可比较的资料', '导入两份或更多资料后即可开始比较。');
  } else {
    const sourceOptions = documents.map((document) => {
      const label = node('label', 'compare-source-option');
      const checkbox = node('input');
      checkbox.type = 'checkbox';
      checkbox.value = String(document.id);
      checkbox.checked = previousIds.has(checkbox.value);
      checkbox.addEventListener('change', updateCompareAvailability);
      label.append(checkbox, node('span', '', document.title));
      label.title = document.path || document.title;
      return label;
    });
    elements.compareSourcePicker.replaceChildren(...sourceOptions);
  }
  const previousFile = elements.filterFile.value;
  const previousType = elements.filterType.value;
  const filePlaceholder = node('option', '', '所有文件');
  filePlaceholder.value = '';
  elements.filterFile.replaceChildren(filePlaceholder);
  const typeValues = [...new Set(documents.map((document) => {
    if (document.file_type) return String(document.file_type).toLowerCase().replace(/^\./, '');
    const path = document.path || document.title || '';
    return path.includes('.') ? path.split('.').pop().toLowerCase() : '';
  }).filter(Boolean))].sort();
  elements.filterType.replaceChildren(new Option('所有类型', ''));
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
  resetConversationForScope();

  renderDocumentList(documents);
  updateCompareAvailability();
  window.dispatchEvent(new Event('documentschanged'));
}

function answerFilters(collection = currentCollection) {
  return {
    collection,
    file: elements.filterFile.value || null,
    file_type: elements.filterType.value || null,
    modified_after: elements.filterAfter.value || null,
    modified_before: elements.filterBefore.value || null,
    document_tags: [...elements.filterDocumentTags.querySelectorAll('input[name="document-tag"]:checked')]
      .map((input) => input.value),
  };
}

function clearAnswerFilters() {
  elements.filterFile.value = '';
  elements.filterType.value = '';
  elements.filterAfter.value = '';
  elements.filterBefore.value = '';
  elements.filterDocumentTags.querySelectorAll('input[name="document-tag"]:checked')
    .forEach((input) => { input.checked = false; });
}

function renderDocumentTagFilters(tags) {
  const selected = new Set(
    [...elements.filterDocumentTags.querySelectorAll('input[name="document-tag"]:checked')]
      .map((input) => input.value),
  );
  const options = [...new Set(tags.map((tag) => String(tag).trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-CN'));
  if (!options.length) {
    elements.filterDocumentTags.replaceChildren(node('span', 'evidence-tag-empty', '当前知识库还没有文档标签'));
    return;
  }
  elements.filterDocumentTags.replaceChildren(...options.map((tag) => {
    const label = node('label', 'evidence-tag-option');
    const checkbox = node('input');
    checkbox.type = 'checkbox';
    checkbox.name = 'document-tag';
    checkbox.value = tag;
    checkbox.checked = selected.has(tag);
    label.append(checkbox, node('span', '', tag));
    return label;
  }));
}

elements.searchCollectionSelect.addEventListener('change', () => {
  elements.collectionSelect.value = elements.searchCollectionSelect.value;
  elements.collectionSelect.dispatchEvent(new Event('change'));
});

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
    showCollectionFeedback(`已创建资料集“${name}”。`);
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
  setButtonBusy(elements.renameCollectionButton, true, '正在重命名…');
  const previousName = currentCollection;
  try {
    await request(`/api/collections/${encodeURIComponent(currentCollection)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_name: newName }),
    });
    selectedKnowledgeBases = new Set(
      [...selectedKnowledgeBases].map((name) => name === previousName ? newName : name),
    );
    currentCollection = newName;
    await refreshCollections();
    elements.collectionSelect.value = newName;
    collectionChanged();
    await Promise.all([refreshStatus(), refreshDocuments()]);
    elements.renamedCollectionName.value = '';
    showCollectionFeedback(`资料集已重命名为“${newName}”。`);
  } catch (error) {
    showCollectionFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.renameCollectionButton, false, '重命名');
  }
});

elements.deleteCollectionButton.addEventListener('click', async () => {
  if (currentCollection === 'default' || !window.confirm(`确定删除资料集“${currentCollection}”及其中已索引的文档吗？`)) return;
  elements.deleteCollectionButton.disabled = true;
  try {
    await request(`/api/collections/${encodeURIComponent(currentCollection)}`, { method: 'DELETE' });
    currentCollection = 'default';
    await refreshCollections();
    collectionChanged();
    await Promise.all([refreshStatus(), refreshDocuments()]);
    showCollectionFeedback('已删除资料集。');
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

elements.importForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const path = elements.folderPath.value.trim();
  if (elements.importKind.value === 'folder') {
    if (folderImportBusy) return;
    if (elements.folderUpload.files?.length) {
      previewBrowserFolder(elements.folderUpload.files);
    } else if (path) {
      await previewServerFolder(path);
    } else {
      elements.importFeedback.textContent = '请选择本地文件夹，或输入工作台所在电脑上的文件夹路径。';
      elements.importFeedback.dataset.kind = 'error';
      elements.importFeedback.hidden = false;
    }
    return;
  }
  const file = elements.uploadFile.files?.[0];
  const importAudio = elements.importKind.value === 'audio';
  const importCollection = currentCollection;
  if (importAudio && !path) return;
  if (!importAudio && !file && !path) {
    elements.importFeedback.textContent = '请选择资料文件，或输入工作台所在电脑上的文件路径。';
    elements.importFeedback.dataset.kind = 'error';
    elements.importFeedback.hidden = false;
    return;
  }
  const ocr = elements.ocrEnabled.checked;
  const showOcrProgress = ocr && Boolean(file && file.name.toLowerCase().endsWith('.pdf'));
  setButtonBusy(elements.importButton, true, '正在导入…');
  elements.importProgress.hidden = false;
  elements.importPageProgress.hidden = true;
  elements.importPageProgress.value = 0;
  elements.importFeedback.hidden = true;
  elements.progressMessage.textContent = importAudio
    ? '正在本机转录录音…'
    : showOcrProgress ? `正在读取文件并识别扫描版 PDF 页面：${file.name}…` : '正在读取文件并建立原文索引…';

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
        const activity = importAudio ? '正在转录录音' : showOcrProgress ? '正在导入并识别页面' : '正在为文档建立索引';
        const pages = progress.page_total ? ` · 第 ${progress.page}/${progress.page_total} 页 · 可搜索 ${progress.searchable_pages || 0} 页 · 已识别 ${progress.ocr_pages || 0} 页` : '';
        elements.progressMessage.textContent = `${activity}${current}${completed}${pages}…`;
        if (progress.page_total) {
          elements.importPageProgress.max = progress.page_total;
          elements.importPageProgress.value = progress.page;
          elements.importPageProgress.hidden = false;
        }
      }
    } catch {
      // Keep the import request in control of the visible result.
    }
  }, 900);

  try {
    const result = await request(file && !importAudio
      ? `/api/upload?filename=${encodeURIComponent(file.name)}&collection=${encodeURIComponent(importCollection)}&ocr=${ocr}`
      : importAudio ? '/api/audio/import' : '/api/import', {
      method: 'POST',
      headers: file && !importAudio ? {} : { 'Content-Type': 'application/json' },
      body: file && !importAudio ? file : JSON.stringify(importAudio
        ? { path, collection: importCollection }
        : { path, collection: importCollection, ocr }),
    });
    finished = true;
    window.clearInterval(progressTimer);
    await refreshStatus();
    await refreshDocuments();
    if (!importAudio && currentCollection === importCollection) {
      showPdfImportPreview(result.preview_documents, result.collection || importCollection);
    }
    elements.uploadFile.value = '';
    const feedback = importAudio
      ? `已添加 ${result.imported ?? result.documents ?? 0} 段录音 · 已索引 ${result.passages ?? 0} 个转录片段`
      : `已添加 ${result.imported ?? result.documents ?? 0} 份文档 · 已索引 ${result.passages ?? 0} 个原文片段`;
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
    elements.importPageProgress.hidden = true;
    setButtonBusy(elements.importButton, false, importAudio ? '导入录音' : '导入文件');
  }
});

function invalidateObsidianPreview() {
  obsidianRequestVersion += 1;
  obsidianPreviewState = null;
  elements.obsidianImportButton.disabled = true;
  elements.obsidianPreview.hidden = true;
  elements.obsidianFeedback.hidden = true;
  elements.obsidianImportErrors.replaceChildren();
  elements.obsidianImportErrors.hidden = true;
}

function renderObsidianPreview(preview) {
  const summary = node('p', 'obsidian-preview-summary',
    `${preview.vault_name} · ${preview.counts.files} 篇笔记 · ${preview.counts.folders} 个文件夹 · ${preview.counts.tags} 个标签`);
  const table = node('table', 'obsidian-preview-table');
  const head = node('thead');
  const header = node('tr');
  ['笔记', '文件夹', '标签', '导入状态'].forEach((label) => header.append(node('th', '', label)));
  head.append(header);
  const body = node('tbody');
  (preview.files || []).forEach((file) => {
    const row = node('tr');
    row.append(
      node('td', '', file.title || file.path),
      node('td', '', file.folder || '根目录'),
      node('td', 'obsidian-tags', file.tags?.length ? file.tags.map((tag) => `#${tag}`).join(' ') : '—'),
      node('td', `obsidian-status obsidian-status-${file.status}`, ({ new: '待导入', unchanged: '无需更新', update: '将更新' })[file.status] || file.status),
    );
    row.title = file.path;
    body.append(row);
  });
  table.append(head, body);
  elements.obsidianPreview.replaceChildren(summary, table);
  elements.obsidianPreview.hidden = false;
}

elements.obsidianVaultPath.addEventListener('input', invalidateObsidianPreview);

elements.obsidianPreviewButton.addEventListener('click', async () => {
  const path = elements.obsidianVaultPath.value.trim();
  const collection = currentCollection;
  const requestVersion = ++obsidianRequestVersion;
  if (!path) {
    elements.obsidianFeedback.textContent = '请输入工作台所在电脑上的 Obsidian 笔记库文件夹路径。';
    elements.obsidianFeedback.dataset.kind = 'error';
    elements.obsidianFeedback.hidden = false;
    return;
  }
  setButtonBusy(elements.obsidianPreviewButton, true, '正在扫描…');
  elements.obsidianImportButton.disabled = true;
  elements.obsidianFeedback.hidden = true;
  elements.obsidianImportErrors.replaceChildren();
  elements.obsidianImportErrors.hidden = true;
  try {
    const preview = await request(`/api/obsidian/preview?path=${encodeURIComponent(path)}&collection=${encodeURIComponent(collection)}`);
    if (requestVersion !== obsidianRequestVersion || collection !== currentCollection || path !== elements.obsidianVaultPath.value.trim()) return;
    obsidianPreviewState = { path, collection };
    renderObsidianPreview(preview);
    elements.obsidianImportButton.disabled = !preview.counts.files;
    elements.obsidianFeedback.textContent = preview.counts.files
      ? '预览完成。确认导入后，笔记将出现在当前知识库并可立即搜索。'
      : '此笔记库没有可导入的 Markdown 笔记。';
    elements.obsidianFeedback.dataset.kind = preview.counts.files ? 'success' : 'error';
    elements.obsidianFeedback.hidden = false;
  } catch (error) {
    if (requestVersion !== obsidianRequestVersion || collection !== currentCollection) return;
    invalidateObsidianPreview();
    elements.obsidianFeedback.textContent = error.message;
    elements.obsidianFeedback.dataset.kind = 'error';
    elements.obsidianFeedback.hidden = false;
  } finally {
    setButtonBusy(elements.obsidianPreviewButton, false, '预览笔记库');
  }
});

elements.obsidianImportButton.addEventListener('click', async () => {
  const preview = obsidianPreviewState;
  if (!preview || preview.collection !== currentCollection || preview.path !== elements.obsidianVaultPath.value.trim()) return;
  if (!window.confirm(`将“${preview.path}”中的 Markdown 笔记导入知识库“${currentCollection}”？`)) return;
  const requestVersion = obsidianRequestVersion;
  setButtonBusy(elements.obsidianImportButton, true, '正在导入…');
  elements.obsidianPreviewButton.disabled = true;
  elements.obsidianFeedback.textContent = '正在索引笔记…';
  elements.obsidianFeedback.dataset.kind = 'success';
  elements.obsidianFeedback.hidden = false;
  try {
    const result = await request('/api/obsidian/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: preview.path, collection: preview.collection }),
    });
    await refreshStatus(preview.collection);
    if (requestVersion !== obsidianRequestVersion || preview.collection !== currentCollection) return;
    await refreshDocuments();
    if (requestVersion !== obsidianRequestVersion || preview.collection !== currentCollection) return;
    const errorCount = result.errors?.length || 0;
    elements.obsidianFeedback.textContent = `导入完成：新增 ${result.imported} 篇，保持不变 ${result.unchanged} 篇，索引 ${result.passages} 个片段${errorCount ? `，${errorCount} 篇未能导入` : ''}。可在文档列表、搜索结果及问答引用中查看原文。`;
    elements.obsidianFeedback.dataset.kind = errorCount ? 'error' : 'success';
    if (errorCount) {
      elements.obsidianImportErrors.replaceChildren(...result.errors.map((item) =>
        node('li', '', `${item.path}：${item.error}`),
      ));
      elements.obsidianImportErrors.hidden = false;
    }
    obsidianPreviewState = null;
    elements.obsidianImportButton.disabled = true;
  } catch (error) {
    if (requestVersion !== obsidianRequestVersion || preview.collection !== currentCollection) return;
    elements.obsidianFeedback.textContent = error.message;
    elements.obsidianFeedback.dataset.kind = 'error';
  } finally {
    elements.obsidianPreviewButton.disabled = false;
    setButtonBusy(elements.obsidianImportButton, false, '确认并导入');
    const previewIsCurrent = obsidianPreviewState
      && obsidianPreviewState.collection === currentCollection
      && obsidianPreviewState.path === elements.obsidianVaultPath.value.trim();
    elements.obsidianImportButton.disabled = !previewIsCurrent;
  }
});

elements.tableFile.addEventListener('change', () => {
  showTableFeedback('');
});

elements.uploadFile.addEventListener('change', () => {
  elements.importFeedback.hidden = true;
  elements.uploadFileLabel.textContent = elements.uploadFile.files?.[0]?.name || '选择资料文件';
  if (elements.uploadFile.files?.[0]) elements.folderPath.value = '';
});

elements.folderUpload.addEventListener('change', () => {
  elements.importFeedback.hidden = true;
  elements.folderPath.value = '';
  elements.folderUploadLabel.textContent = elements.folderUpload.files?.[0]?.webkitRelativePath?.split('/')[0] || '选择本地文件夹';
  updateDirectorySyncControls();
  previewBrowserFolder(elements.folderUpload.files || []);
});

elements.folderPath.addEventListener('input', () => {
  if (elements.importKind.value !== 'folder') return;
  elements.folderUpload.value = '';
  elements.folderUploadLabel.textContent = '选择本地文件夹';
  updateDirectorySyncControls();
  invalidateFolderImportPreview();
});

elements.directorySyncEnabled.addEventListener('change', () => {
  if (elements.importKind.value !== 'folder' || elements.folderUpload.files?.length) return;
  const path = elements.folderPath.value.trim();
  if (path) previewServerFolder(path);
  else invalidateFolderImportPreview();
});

elements.ocrEnabled.addEventListener('change', () => {
  if (elements.importKind.value !== 'folder') return;
  if (elements.folderUpload.files?.length) previewBrowserFolder(elements.folderUpload.files);
  else invalidateFolderImportPreview();
});

elements.folderImportConfirm.addEventListener('click', importFolderPreview);
elements.folderImportAsk.addEventListener('click', () => {
  setWorkspaceView('workspace');
  window.questionSourceFilters.restoreAll();
  clearAnswerFilters();
  resetConversation();
  elements.question.scrollIntoView({ behavior: 'smooth', block: 'center' });
  elements.question.focus({ preventScroll: true });
});

elements.importKind.addEventListener('change', () => {
  invalidateFolderImportPreview();
  const importAudio = elements.importKind.value === 'audio';
  const importFolder = elements.importKind.value === 'folder';
  updateDirectorySyncControls();
  elements.importTitle.textContent = importAudio ? '添加录音' : importFolder ? '导入整个资料文件夹' : '添加资料';
  elements.importDescription.textContent = importAudio
    ? '将本机的 WAV、MP3、M4A、FLAC 或 OGG 录音转录并导入此资料集。'
    : importFolder
      ? '选择本地文件夹或输入服务器本机文件夹路径。服务器路径可选择完整同步或仅导入所选文件；本地选择始终仅上传所选文件。'
      : '上传 PDF、Markdown 或纯文本文件，也可选择文件夹批量导入。';
  elements.folderPathLabel.textContent = importAudio ? '录音文件路径' : importFolder ? '本机文件夹路径' : '文件夹或文件路径';
  elements.folderPath.placeholder = importAudio ? '/录音/路径.wav' : importFolder ? '也可输入服务器本机文件夹路径' : '也可输入服务器本机路径';
  elements.uploadFileLabel.hidden = importAudio || importFolder;
  elements.uploadFile.hidden = importAudio || importFolder;
  elements.folderUploadLabel.hidden = !importFolder;
  elements.folderPath.hidden = false;
  elements.ocrControls.hidden = importAudio;
  elements.ocrNote.hidden = importAudio;
  elements.importButton.querySelector('span').textContent = importAudio ? '导入录音' : importFolder ? '扫描文件夹' : '导入文件';
  elements.importFeedback.hidden = true;
  if (importFolder && elements.folderUpload.files?.length) previewBrowserFolder(elements.folderUpload.files);
});

elements.tableUploadForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = elements.tableFile.files?.[0];
  if (!file) return;
  setButtonBusy(elements.tablePreviewButton, true, '正在导入…');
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
    showTableFeedback(`已将 ${table.filename} 导入“${currentCollection}”。`);
  } catch (error) {
    showTableFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.tablePreviewButton, false, '导入表格');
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
  setButtonBusy(elements.tableCalculateButton, true, '正在计算…');
  elements.tableAnswer.replaceChildren(node('div', 'loading-state', '正在根据来源行计算…'));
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
    setButtonBusy(elements.tableCalculateButton, false, '计算');
  }
});

elements.refreshTablesButton.addEventListener('click', () => {
  refreshTableList().catch((error) => showTableFeedback(error.message, 'error'));
});

function setSearchExportStatus(message, kind = '') {
  elements.searchExportStatus.textContent = message;
  if (kind) elements.searchExportStatus.dataset.kind = kind;
  else delete elements.searchExportStatus.dataset.kind;
}

function cancelSearchExport() {
  searchExportRequestVersion += 1;
  searchExportController?.abort();
  searchExportController = null;
  searchExportBusy = false;
  elements.searchExportButton.textContent = '导出所选 Markdown';
}

function resetSearchResultControls() {
  searchSourceScope = null;
  elements.searchScope.replaceChildren();
  elements.searchScope.hidden = true;
  elements.searchSourceFilter.value = '';
  elements.searchSourceFilter.disabled = true;
  elements.searchSourceOptions.replaceChildren();
  elements.searchResultCount.textContent = '显示 0 / 0 条片段';
  elements.searchExportButton.disabled = true;
  setSearchExportStatus('');
}

function updateSearchResultControls() {
  const rows = [...elements.searchResults.querySelectorAll('.search-result-item')];
  const query = elements.searchSourceFilter.value.trim().toLowerCase();
  let visibleCount = 0;
  let selectedVisibleCount = 0;
  rows.forEach((row) => {
    const matches = row.dataset.sourceTitle.toLowerCase().includes(query);
    row.hidden = !matches;
    if (!matches) return;
    visibleCount += 1;
    if (row.querySelector('.search-result-checkbox')?.checked) selectedVisibleCount += 1;
  });
  const empty = elements.searchResults.querySelector('.search-filter-empty');
  if (empty) empty.hidden = !rows.length || visibleCount > 0;
  elements.searchSourceFilter.disabled = rows.length === 0;
  elements.searchResultCount.textContent = `显示 ${visibleCount} / ${rows.length} 条片段 · 当前筛选下已选 ${selectedVisibleCount} 条`;
  elements.searchExportButton.disabled = searchExportBusy || selectedVisibleCount === 0;
}

function searchSourceTitle(source) {
  return source.title || source.document || '未命名文档';
}

function createSearchResultRow(source, collection) {
  const title = searchSourceTitle(source);
  const row = node('div', 'search-result-item');
  row.dataset.sourceTitle = title;
  const canExport = source.id !== undefined && source.id !== null
    && Number.isSafeInteger(Number(source.id)) && Number(source.id) > 0;
  if (canExport) row.dataset.sourceId = String(source.id);
  const selectLabel = node('label', 'search-result-select');
  const checkbox = document.createElement('input');
  checkbox.type = 'checkbox';
  checkbox.className = 'search-result-checkbox';
  checkbox.disabled = !canExport;
  checkbox.setAttribute('aria-label', `选择用于导出：${title}`);
  checkbox.addEventListener('change', () => {
    setSearchExportStatus('');
    updateSearchResultControls();
  });
  selectLabel.append(checkbox, node('span', '', canExport ? '选择片段' : '此片段暂不可导出'));
  row.append(selectLabel, makeSourceCard(source, false, '', collection, true, false, false, true));
  return row;
}

function renderSearchResults(results, collection) {
  const rows = results.map((result) => createSearchResultRow(result, collection));
  const titles = [...new Set(results.map(searchSourceTitle))];
  elements.searchSourceOptions.replaceChildren(...titles.map((title) => {
    const option = node('option');
    option.value = title;
    return option;
  }));
  const noMatches = node('div', 'empty-state search-filter-empty');
  noMatches.hidden = true;
  noMatches.append(
    node('span', 'empty-icon', '⌕'),
    node('p', '', '没有匹配的来源'),
    node('span', '', '请修改来源名称或关键词。'),
  );
  elements.searchResults.replaceChildren(...rows, noMatches);
  updateSearchResultControls();
}

function escapeMarkdownText(value) {
  return String(value ?? '').replace(/[\r\n]+/g, ' ').trim()
    .replace(/([\\`*_{}\[\]()#+\-.!|>~])/g, '\\$1') || '原文片段';
}

function markdownCodeBlock(text) {
  const longestBacktickRun = (text.match(/`+/g) || []).reduce(
    (longest, run) => Math.max(longest, run.length),
    0,
  );
  const fence = '`'.repeat(Math.max(3, longestBacktickRun + 1));
  return `${fence}\n${text}\n${fence}`;
}

function searchExportTextOrigin(payload) {
  if (payload.text_origin === 'original' && payload.source_verified) {
    return '原始文件文本（已与索引逐段核对）';
  }
  if (payload.text_origin === 'pdf_text' && payload.source_verified) {
    return 'PDF 文本层（已与索引逐段核对；不代表扫描页视觉原文）';
  }
  if (payload.text_origin === 'ocr_index') {
    return 'OCR 识别与索引文本（非视觉原文）';
  }
  if (payload.text_origin === 'index') {
    return '索引快照（非原文）';
  }
  return payload.source_verified ? '已校验来源文本' : '来源未验证（不得视为原文）';
}

function searchExportScopeMarkdown(scope, resultCount) {
  if (!scope || typeof scope !== 'object') return '';
  const matchedDocumentCount = Array.isArray(scope.matched_document_ids)
    ? scope.matched_document_ids.length
    : 0;
  const scopeLines = ['## 检索范围'];
  if (scope.mode === 'selected') {
    scopeLines.push(`- 范围：仅所选 ${Number(scope.document_count) || 0} 份资料`);
    (Array.isArray(scope.documents) ? scope.documents : []).forEach((document) => {
      if (document && document.title) {
        scopeLines.push(`- 范围资料：${escapeMarkdownText(document.title)}（ID：${document.id}）`);
      }
    });
  } else {
    scopeLines.push(`- 范围：整个知识库（${Number(scope.document_count) || 0} 份资料）`);
  }
  scopeLines.push(`- 命中：${matchedDocumentCount} 份资料，${resultCount} 个片段`);
  return scopeLines.join('\n');
}

function buildSearchExportMarkdown(sources, scope = null) {
  const sections = sources.map((source, index) => {
    const location = escapeMarkdownText(formatLocation(source.location));
    const file = source.filename ? `\n- 文件：${escapeMarkdownText(source.filename)}` : '';
    return `## ${index + 1}. ${escapeMarkdownText(source.title)}\n\n- 来源：${escapeMarkdownText(source.title)}${file}\n- 位置：${location}\n- 文本状态：${escapeMarkdownText(source.textOrigin)}\n\n${markdownCodeBlock(source.text)}`;
  });
  const scopeSection = searchExportScopeMarkdown(scope, sources.length);
  const content = scopeSection ? `${scopeSection}\n\n${sections.join('\n\n')}` : sections.join('\n\n');
  return `# 搜索片段导出\n\n${content}\n`;
}

async function exportSelectedSearchResults() {
  const selectedRows = [...elements.searchResults.querySelectorAll('.search-result-item')]
    .filter((row) => !row.hidden && row.querySelector('.search-result-checkbox:checked:not(:disabled)'));
  if (!selectedRows.length || searchExportBusy) return;

  const collection = currentCollection;
  const revision = collectionRevision;
  const requestVersion = ++searchExportRequestVersion;
  const controller = new AbortController();
  searchExportController = controller;
  searchExportBusy = true;
  elements.searchExportButton.textContent = '正在导出…';
  updateSearchResultControls();
  setSearchExportStatus(`正在读取 ${selectedRows.length} 个搜索片段…`);
  try {
    const sources = await Promise.all(selectedRows.map(async (row) => {
      const params = new URLSearchParams({ collection });
      const payload = await request(`/api/source-preview/${encodeURIComponent(row.dataset.sourceId)}?${params}`, {
        signal: controller.signal,
      });
      if (typeof payload.hit?.text !== 'string') {
        throw new Error(`“${row.dataset.sourceTitle}”未返回段落文本。`);
      }
      const hit = payload.hit;
      return {
        title: payload.source?.title || row.dataset.sourceTitle,
        filename: payload.source?.filename || '',
        location: hit.location ?? (hit.page !== undefined && hit.page !== null ? { page: hit.page } : null),
        textOrigin: searchExportTextOrigin(payload),
        text: hit.text,
      };
    }));
    if (requestVersion !== searchExportRequestVersion || collection !== currentCollection || revision !== collectionRevision) return;
    const file = new Blob([buildSearchExportMarkdown(sources, searchSourceScope)], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(file);
    const link = node('a');
    link.href = url;
    link.download = '搜索片段.md';
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setSearchExportStatus(`已导出 ${sources.length} 个搜索片段（含来源、位置与文本状态）。`, 'success');
  } catch (error) {
    if (requestVersion === searchExportRequestVersion && error.name !== 'AbortError') {
      setSearchExportStatus(`导出失败：${error.message}`, 'error');
    }
  } finally {
    if (requestVersion === searchExportRequestVersion) {
      searchExportController = null;
      searchExportBusy = false;
      elements.searchExportButton.textContent = '导出所选 Markdown';
      updateSearchResultControls();
    }
  }
}

elements.searchSourceFilter.addEventListener('input', () => {
  setSearchExportStatus('');
  updateSearchResultControls();
});
elements.searchExportButton.addEventListener('click', () => {
  void exportSelectedSearchResults();
});

elements.searchForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const query = elements.searchQuery.value.trim();
  if (!query) return;
  if (!window.questionSourceFilters.canSubmit()) return;
  cancelSearchExport();
  resetSearchResultControls();
  const collection = currentCollection;
  const revision = collectionRevision;
  const requestVersion = ++searchRequestVersion;
  setButtonBusy(elements.searchButton, true, '正在搜索…');
  elements.searchResults.replaceChildren(node('div', 'loading-state', '正在搜索已索引的原文片段…'));
  try {
    const searchParams = new URLSearchParams({ q: query, collection });
    const documentIds = window.questionSourceFilters.documentIds();
    if (documentIds !== null) {
      documentIds.forEach((documentId) => searchParams.append('document_ids', String(documentId)));
    }
    answerFilters(collection).document_tags.forEach((tag) => searchParams.append('document_tags', tag));
    const payload = await request(`/api/search?${searchParams}`);
    if (collection !== currentCollection || revision !== collectionRevision || requestVersion !== searchRequestVersion) return;
    searchSourceScope = payload.source_scope || null;
    if (payload.source_scope) {
      elements.searchScope.replaceChildren(window.questionSourceFilters.renderScope(payload.source_scope));
      elements.searchScope.hidden = false;
    }
    const results = payload.results || [];
    if (!results.length) {
      showEmpty(elements.searchResults, '当前检索范围内没有匹配的原文片段', '请调整资料范围或关键词后重试；不会自动搜索范围外的资料。');
    } else {
      renderSearchResults(results, collection);
    }
  } catch (error) {
    if (collection === currentCollection && revision === collectionRevision && requestVersion === searchRequestVersion) {
      showEmpty(elements.searchResults, '搜索失败', error.message);
    }
  } finally {
    if (requestVersion === searchRequestVersion) setButtonBusy(elements.searchButton, false, '搜索');
  }
});

elements.newConversationButton.addEventListener('click', () => resetConversation({ focus: true }));
elements.askEvidenceFilters.addEventListener('change', resetConversationForScope);
window.addEventListener('questionsourceschange', () => {
  searchRequestVersion += 1;
  cancelSearchExport();
  resetSearchResultControls();
  setButtonBusy(elements.searchButton, false, '搜索');
  showEmpty(elements.searchResults, '资料范围已更改', '请重新搜索，结果将仅来自当前资料范围。');
  resetConversationForScope();
});

elements.askForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (conversationBusy) return;
  resetConversationForScope();
  const question = elements.question.value.trim();
  if (!question) return;
  const compareKnowledgeBases = elements.knowledgeBaseCompareEnabled.checked;
  const collections = [...selectedKnowledgeBases];
  if (compareKnowledgeBases && collections.length < 2) {
    elements.answerArea.replaceChildren(node('p', 'answer-error', '请选择至少两个知识库。'));
    return;
  }
  if (!compareKnowledgeBases && !window.questionSourceFilters.canSubmit()) return;
  const collection = currentCollection;
  const revision = collectionRevision;
  const selection = inlineSelection ? { ...inlineSelection } : null;
  const history = conversationTurns.slice(-conversationContextLimit).map((turn) => ({
    question: [...turn.question].slice(0, 2000).join(''),
    answer: [...turn.answer].slice(0, 20000).join(''),
  }));
  const requestVersion = ++askRequestVersion;
  conversationScopeKey = compareKnowledgeBases ? null : questionScopeKey();
  conversationBusy = true;
  conversationNotice = '';
  pendingAnswerSnapshot = { nodes: [...elements.answerArea.childNodes], answer: currentAnswerForExport };
  currentAnswerForExport = null;
  renderConversation();
  setButtonBusy(elements.askButton, true, '正在思考…');
  elements.answerArea.replaceChildren(node('div', 'loading-state', '正在查找相关原文片段…'));
  try {
    if (compareKnowledgeBases) {
      const comparison = await request('/api/knowledge-base-compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, collections }),
      });
      if (collection !== currentCollection || revision !== collectionRevision || requestVersion !== askRequestVersion) return;
      renderKnowledgeBaseComparison(comparison);
      return;
    }
    const answer = await request('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        ...answerFilters(collection),
        document_ids: window.questionSourceFilters.documentIds(),
        history,
        ...(selection ? {
          selected_text: selection.text,
          selected_passage_id: selection.passage_id,
          selected_start_offset: selection.start_offset,
          selected_end_offset: selection.end_offset,
        } : {}),
      }),
    });
    if (collection !== currentCollection || revision !== collectionRevision || requestVersion !== askRequestVersion) return;
    const content = document.createElement('div');
    if (history.length) {
      const earlier = node('details', 'answer-follow-up-history');
      earlier.append(node('summary', '', `已结合 ${history.length} 轮先前问答`));
      const turns = node('ol', 'answer-follow-up-turns');
      history.forEach((turn) => {
        const item = node('li');
        item.append(node('strong', '', turn.question), node('p', '', turn.answer));
        turns.append(item);
      });
      earlier.append(turns);
      content.append(earlier);
    }
    const mode = answer.mode === 'llm' ? 'llm' : 'extractive';
    const modeLabel = mode === 'llm' ? '模型生成的答案' : '提取式答案 · 离线';
    const badge = node('span', 'answer-mode', modeLabel);
    badge.dataset.mode = mode;
    content.append(badge);
    if (answer.source_scope) content.append(window.questionSourceFilters.renderScope(answer.source_scope));
    const selectedText = renderAnswerSelection(answer.selection);
    if (selectedText) content.append(selectedText);
    if (answer.notice) content.append(node('p', 'answer-notice', answer.notice));
    const sources = normalizeCitationSources(answer.sources);
    const targets = citationTargetIds(sources);
    let clearSourceFilter = () => {};
    content.append(renderAnswerWithCitations(answer.answer, sources, targets, (targetId) => {
      clearSourceFilter();
      focusCitationTarget(targetId);
    }));
    if (!sources.length) {
      content.append(node('p', 'answer-notice', '未检索到可引用的原文出处；此回答没有文档来源支持。'));
    }
    if (sources.length) {
      content.append(node('h3', 'sources-heading', '文档中的依据'));
      const sourceList = node('div', 'source-list');
      sourceList.id = 'answer-source-filter-results';
      const sourcePackCheckboxes = [];
      const sourceRows = sources.map((source) => {
        const citationNumber = source.citation_number;
        const row = node('div', 'source-pack-source-row');
        row.id = targets.get(citationNumber);
        row.tabIndex = -1;
        row.setAttribute('aria-label', `引用 [${citationNumber}]：${source.title || source.document || '未命名文档'}`);
        const checkboxLabel = node('label', 'source-pack-source-select');
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.className = 'source-pack-source-checkbox';
        checkbox.classList.add('answer-note-source-checkbox');
        checkbox.setAttribute('aria-label', `选择引用 [${citationNumber}] ${source.title || source.document || '未命名文档'}`);
        checkboxLabel.append(checkbox, node('span', '', `选择 [${citationNumber}]`));
        row.append(checkboxLabel, makeSourceCard(source, true, citationNumber, collection, true, false, true, true));
        sourcePackCheckboxes.push(checkbox);
        return row;
      });
      sourceList.append(...sourceRows);

      const sourceFilter = node('div', 'answer-source-filter');
      const sourceSearch = node('input', 'answer-source-filter-input');
      sourceSearch.id = 'answer-source-file-search';
      sourceSearch.type = 'search';
      sourceSearch.placeholder = '输入文件名，如 2025';
      sourceSearch.setAttribute('aria-controls', sourceList.id);
      const sourceSearchLabel = node('label', 'answer-source-filter-label', '按来源文件筛选');
      sourceSearchLabel.htmlFor = sourceSearch.id;
      const sourceFilterHint = node('p', 'answer-source-filter-hint', '只筛选当前引用列表，不改变答案或勾选状态。导出资料包包含所有已勾选的引用。');
      sourceFilterHint.id = 'answer-source-filter-hint';
      sourceSearch.setAttribute('aria-describedby', sourceFilterHint.id);
      const sourceFilterStatus = node('span', 'answer-source-filter-status');
      sourceFilterStatus.id = 'answer-source-filter-status';
      sourceFilterStatus.setAttribute('role', 'status');
      const sourceFilterEmpty = node('p', 'answer-source-filter-empty', '没有匹配的来源文件。清空搜索框可显示全部引用。');
      sourceFilterEmpty.id = 'answer-source-filter-empty';

      const updateSourceFilter = () => {
        const query = sourceSearch.value.trim().toLowerCase();
        let matched = 0;
        sourceRows.forEach((row, index) => {
          const source = sources[index];
          const visible = !query || [source.title, source.document, source.file].some(
            (name) => typeof name === 'string' && name.toLowerCase().includes(query),
          );
          row.hidden = !visible;
          if (visible) matched += 1;
        });
        sourceFilterStatus.textContent = `显示 ${matched} / ${sources.length} 条引用`;
        sourceFilterEmpty.hidden = matched > 0;
      };
      clearSourceFilter = () => {
        sourceSearch.value = '';
        updateSourceFilter();
      };
      sourceSearch.addEventListener('input', updateSourceFilter);
      updateSourceFilter();
      sourceFilter.append(sourceSearchLabel, sourceSearch, sourceFilterStatus, sourceFilterHint);
      content.append(sourceFilter, sourceList, sourceFilterEmpty);

      const sourcePackRow = node('div', 'answer-export-row source-pack-export-row');
      const sourcePackButton = node('button', 'button button-outline source-pack-export-button', '导出引用资料包');
      sourcePackButton.type = 'button';
      sourcePackButton.disabled = true;
      const sourceStudyRow = node('div', 'answer-export-row source-study-card-row');
      const sourceStudyButton = node('button', 'button button-outline source-study-card-button', '根据所选引用生成卡片');
      sourceStudyButton.id = 'source-study-cards-button';
      sourceStudyButton.type = 'button';
      sourceStudyButton.disabled = true;
      const sourceStudyFeedback = node('span', 'answer-export-feedback source-study-card-selection-status');
      sourceStudyFeedback.setAttribute('role', 'status');
      sourceStudyFeedback.textContent = '已选择 0 条引用';
      const sourcePackFeedback = node('span', 'answer-export-feedback source-pack-selection-status');
      sourcePackFeedback.setAttribute('role', 'status');
      sourcePackFeedback.textContent = '已选择 0 条引用';
      sourcePackCheckboxes.forEach((checkbox) => {
        checkbox.addEventListener('change', () => {
          const selectedCount = sourcePackCheckboxes.filter((item) => item.checked).length;
          sourcePackButton.disabled = selectedCount === 0;
          sourceStudyButton.disabled = selectedCount === 0;
          sourceStudyFeedback.textContent = `已选择 ${selectedCount} 条引用`;
          delete sourceStudyFeedback.dataset.kind;
          sourcePackFeedback.textContent = `已选择 ${selectedCount} 条引用`;
          delete sourcePackFeedback.dataset.kind;
        });
      });
      sourceStudyButton.addEventListener('click', () => {
        if (currentAnswerForExport !== answerForExport || currentCollection !== collection || sourceStudyButton.disabled) return;
        const selectedSources = sources.flatMap((source, index) => sourcePackCheckboxes[index].checked
          ? [{ ...source, citation_number: source.citation_number }]
          : []);
        const passages = selectedSources.map((source) => Number(source.id)).filter((id) => Number.isInteger(id) && id > 0);
        if (!passages.length) {
          sourceStudyFeedback.textContent = '所选引用缺少可用的原文片段编号。';
          sourceStudyFeedback.dataset.kind = 'error';
          return;
        }
        setWorkspaceView('study-cards');
        window.dispatchEvent(new Event('studycardsview'));
        window.dispatchEvent(new CustomEvent('studycardsources', {
          detail: { collection, passages, sources: selectedSources, topic: question },
        }));
      });
      sourcePackButton.addEventListener('click', async () => {
        if (currentAnswerForExport !== answerForExport || currentCollection !== collection || sourcePackButton.disabled) return;
        const selectedSources = sources.flatMap((source, index) => sourcePackCheckboxes[index].checked
          ? [{ ...source, citation_number: source.citation_number }]
          : []);
        if (!selectedSources.length) return;
        sourcePackButton.disabled = true;
        sourcePackCheckboxes.forEach((checkbox) => { checkbox.disabled = true; });
        sourcePackButton.textContent = '正在生成资料包…';
        sourcePackFeedback.textContent = '';
        delete sourcePackFeedback.dataset.kind;
        try {
          const response = await fetch('/api/source-pack-export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ...answerForExport, sources: selectedSources }),
          });
          if (!response.ok) {
            const payload = await response.json();
            throw new Error(payload.detail || `导出失败（${response.status}）`);
          }
          const blob = await response.blob();
          if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
          const downloadUrl = URL.createObjectURL(blob);
          const link = document.createElement('a');
          const disposition = response.headers.get('Content-Disposition') || '';
          link.href = downloadUrl;
          link.download = disposition.match(/filename="?([^";]+)"?/i)?.[1] || 'source-pack.md';
          document.body.append(link);
          link.click();
          link.remove();
          window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
          sourcePackFeedback.textContent = '已下载引用资料包。';
        } catch (error) {
          sourcePackFeedback.textContent = error.message;
          sourcePackFeedback.dataset.kind = 'error';
        } finally {
          sourcePackButton.textContent = '导出引用资料包';
          sourcePackCheckboxes.forEach((checkbox) => { checkbox.disabled = false; });
          sourcePackButton.disabled = !sourcePackCheckboxes.some((checkbox) => checkbox.checked);
        }
      });
      sourcePackRow.append(sourcePackButton, sourcePackFeedback);
      content.append(sourcePackRow);
      sourceStudyRow.append(sourceStudyButton, sourceStudyFeedback);
      content.append(sourceStudyRow);
    }

    const answerForExport = {
      question,
      collection,
      answer: answer.answer || '',
      mode: answer.mode,
      sources,
    };
    currentAnswerForExport = answerForExport;
    const exportRow = node('div', 'answer-export-row');
    const previewButton = node('button', 'button button-outline answer-export-button', '预览 Markdown 答案卡');
    previewButton.type = 'button';
    const citationsPreviewButton = node('button', 'button button-outline answer-export-button', '预览 Markdown 引用清单');
    citationsPreviewButton.type = 'button';
    const citationsDownloadButton = node('button', 'button button-outline answer-export-button', '下载 Markdown 引用清单');
    citationsDownloadButton.type = 'button';
    const citationsUnavailableMessage = '没有可用的引用来源，无法预览或下载引用清单。';
    citationsPreviewButton.disabled = !sources.length;
    citationsPreviewButton.title = citationsPreviewButton.disabled ? citationsUnavailableMessage : '预览已验证的引用清单';
    citationsDownloadButton.disabled = !sources.length;
    citationsDownloadButton.title = citationsDownloadButton.disabled ? citationsUnavailableMessage : '下载已验证的 Markdown 引用清单';
    const markdownButton = node('button', 'button button-outline answer-export-button', '下载 Markdown 答案卡');
    markdownButton.type = 'button';
    const docxButton = node('button', 'button button-outline answer-docx-export-button', '下载 Word 文档');
    docxButton.type = 'button';
    const addToFaqBookButton = node('button', 'button button-outline faq-book-add-button', '加入手册');
    addToFaqBookButton.type = 'button';
    const noteSaveButton = node('button', 'button button-outline answer-note-button', '保存引用笔记');
    noteSaveButton.id = 'answer-note-save-button';
    noteSaveButton.type = 'button';
    noteSaveButton.disabled = !answer.answer?.trim() || !sources.length;
    noteSaveButton.title = noteSaveButton.disabled
      ? '有回答和引用来源后即可保存'
      : '选择要保存的引用，并填写笔记标题';
    const noteForm = node('form', 'answer-note-save-form');
    noteForm.hidden = true;
    const noteTitleLabel = node('label', '', '笔记标题');
    const noteTitleInput = node('input', 'answer-note-title-input');
    noteTitleInput.id = 'answer-note-title';
    noteTitleInput.type = 'text';
    noteTitleInput.maxLength = 200;
    noteTitleInput.required = true;
    noteTitleInput.value = question;
    noteTitleLabel.append(noteTitleInput);
    const selectedExcerptLabel = node('label', '', '选中片段（选填）');
    const selectedExcerptInput = node('textarea', 'answer-note-selected-excerpt-input');
    selectedExcerptInput.id = 'answer-note-selected-excerpt';
    selectedExcerptInput.rows = 2;
    selectedExcerptInput.maxLength = 10000;
    selectedExcerptInput.placeholder = '粘贴所选引用中的具体原文片段';
    selectedExcerptLabel.append(selectedExcerptInput);
    const noteSubmitButton = node('button', 'button button-green', '保存笔记');
    noteSubmitButton.id = 'answer-note-submit';
    noteSubmitButton.type = 'submit';
    noteSubmitButton.disabled = true;
    const noteSelectionStatus = node('span', 'answer-export-feedback answer-note-selection-status', '在上方勾选要保存的引用');
    noteSelectionStatus.setAttribute('role', 'status');
    const noteFeedback = node('span', 'answer-export-feedback answer-note-feedback');
    noteFeedback.id = 'answer-note-feedback';
    noteFeedback.setAttribute('role', 'status');
    const updateNoteSelection = () => {
      if (noteSubmitButton.dataset.saveState) {
        noteSubmitButton.disabled = true;
        return;
      }
      const selectedSources = [...content.querySelectorAll('.answer-note-source-checkbox')]
        .flatMap((checkbox, index) => checkbox.checked ? [sources[index]] : []);
      const selectedCount = selectedSources.length;
      const excerpt = selectedExcerptInput.value.trim();
      const excerptMatches = !excerpt || selectedSources.some((source) => (
        String(source.excerpt || source.content || '').includes(excerpt)
      ));
      noteSubmitButton.disabled = selectedCount === 0 || !noteTitleInput.value.trim() || !excerptMatches;
      noteSelectionStatus.textContent = !selectedCount
        ? '在上方勾选要保存的引用'
        : excerpt && !excerptMatches
          ? '选中片段必须来自已选引用中的原文'
          : `已选择 ${selectedCount} 条引用`;
    };
    noteTitleInput.addEventListener('input', updateNoteSelection);
    selectedExcerptInput.addEventListener('input', updateNoteSelection);
    content.querySelectorAll('.answer-note-source-checkbox').forEach((checkbox) => {
      checkbox.addEventListener('change', updateNoteSelection);
    });
    noteForm.append(noteTitleLabel, selectedExcerptLabel, noteSelectionStatus, noteSubmitButton);
    noteSaveButton.addEventListener('click', () => {
      noteForm.hidden = !noteForm.hidden;
      noteSaveButton.setAttribute('aria-expanded', String(!noteForm.hidden));
      if (!noteForm.hidden) {
        updateNoteSelection();
        noteTitleInput.focus({ preventScroll: true });
      }
    });
    const bookmarkButton = node('button', 'button button-outline answer-bookmark-button', '收藏为笔记');
    bookmarkButton.type = 'button';
    bookmarkButton.disabled = !answer.answer?.trim() || !sources.length;
    bookmarkButton.title = bookmarkButton.disabled
      ? '有回答和引用来源后即可收藏'
      : '保存当前问题、完整回答和全部引用来源';
    const chatPinButton = node('button', 'button button-outline answer-export-button', '收藏问答');
    chatPinButton.id = 'chat-pin-toggle-button';
    chatPinButton.type = 'button';
    chatPinButton.setAttribute('aria-pressed', 'false');
    const chatPinFeedback = node('span', 'answer-export-feedback chat-pin-feedback');
    chatPinFeedback.setAttribute('role', 'status');
    updateChatPinToggle(chatPinButton, answerForExport);
    chatPinButton.addEventListener('click', () => {
      void toggleChatPin(answerForExport, chatPinButton, chatPinFeedback);
    });
    const bookmarkFeedback = node('span', 'answer-export-feedback answer-bookmark-feedback');
    bookmarkFeedback.setAttribute('role', 'status');
    bookmarkButton.addEventListener('click', () => {
      if (currentAnswerForExport !== answerForExport || currentCollection !== collection || bookmarkButton.disabled) return;
      window.dispatchEvent(new CustomEvent('answerbookmarkadd', {
        detail: {
          question, answer: answer.answer || '', mode: answer.mode, sources, collection,
          button: bookmarkButton, feedback: bookmarkFeedback,
        },
      }));
    });
    noteForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (currentAnswerForExport !== answerForExport || currentCollection !== collection || noteSubmitButton.disabled) return;
      const selectedSources = sources.flatMap((source, index) => {
        if (!content.querySelectorAll('.answer-note-source-checkbox')[index]?.checked) return [];
        const excerpt = selectedExcerptInput.value.trim();
        const hasExcerpt = excerpt && String(source.excerpt || source.content || '').includes(excerpt);
        return [{
          ...source,
          citation_index: source.citation_number,
          ...(hasExcerpt ? { selected_excerpt: excerpt } : {}),
        }];
      });
      window.dispatchEvent(new CustomEvent('answernoteadd', {
        detail: {
          question, answer: answer.answer || '', mode: answer.mode, sources: selectedSources,
          title: noteTitleInput.value.trim(), collection,
          button: noteSubmitButton, feedback: noteFeedback,
        },
      }));
    });
    const addToFaqBookFeedback = node('span', 'answer-export-feedback');
    addToFaqBookFeedback.setAttribute('role', 'status');
    const previewFeedback = node('span', 'answer-export-feedback answer-preview-feedback');
    previewFeedback.setAttribute('role', 'status');
    const citationsFeedback = node('span', 'answer-export-feedback citations-export-feedback');
    citationsFeedback.setAttribute('role', 'status');
    if (!sources.length) citationsFeedback.textContent = citationsUnavailableMessage;
    const markdownPreview = node('section', 'answer-markdown-preview');
    markdownPreview.hidden = true;
    markdownPreview.setAttribute('aria-label', 'Markdown 答案卡预览');
    const markdownPreviewHeading = node('h3', '', 'Markdown 答案卡预览');
    markdownPreview.append(markdownPreviewHeading);
    const markdownPreviewText = node('pre', 'answer-markdown-preview-content');
    markdownPreview.append(markdownPreviewText);
    const markdownFeedback = node('span', 'answer-export-feedback');
    markdownFeedback.setAttribute('role', 'status');
    const docxFeedback = node('span', 'answer-export-feedback');
    docxFeedback.setAttribute('role', 'status');
    previewButton.addEventListener('click', async () => {
      if (currentAnswerForExport !== answerForExport || currentCollection !== collection || previewButton.disabled) return;
      previewButton.disabled = true;
      previewButton.textContent = '正在生成预览…';
      previewFeedback.textContent = '';
      delete previewFeedback.dataset.kind;
      markdownPreview.hidden = true;
      markdownPreviewHeading.textContent = 'Markdown 答案卡预览';
      markdownPreview.setAttribute('aria-label', 'Markdown 答案卡预览');
      markdownPreviewText.textContent = '';
      try {
        const response = await fetch('/api/answer-preview', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(answerForExport),
        });
        if (!response.ok) throw new Error('预览请求失败');
        const payload = await response.json();
        if (!payload || typeof payload.markdown !== 'string') throw new Error('预览内容无效');
        if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
        markdownPreviewText.textContent = payload.markdown;
        markdownPreview.hidden = false;
        previewFeedback.textContent = '预览已生成。';
      } catch {
        if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
        previewFeedback.textContent = 'Markdown 答案卡预览失败，请稍后重试。';
        previewFeedback.dataset.kind = 'error';
      } finally {
        previewButton.disabled = false;
        previewButton.textContent = '预览 Markdown 答案卡';
      }
    });
    async function runCitationAction(action) {
      const isPreview = action === 'preview';
      const button = isPreview ? citationsPreviewButton : citationsDownloadButton;
      const idleLabel = isPreview ? '预览 Markdown 引用清单' : '下载 Markdown 引用清单';
      if (currentAnswerForExport !== answerForExport || currentCollection !== collection || button.disabled) return;
      button.disabled = true;
      button.textContent = isPreview ? '正在生成引用预览…' : '正在准备引用清单…';
      citationsFeedback.textContent = '';
      delete citationsFeedback.dataset.kind;
      if (isPreview) {
        markdownPreview.hidden = true;
        markdownPreviewHeading.textContent = 'Markdown 引用清单预览';
        markdownPreview.setAttribute('aria-label', 'Markdown 引用清单预览');
        markdownPreviewText.textContent = '';
      }
      try {
        const response = await fetch(isPreview ? '/api/citations-preview' : '/api/citations-export', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(answerForExport),
        });
        if (!response.ok) {
          const payload = await response.json();
          throw new Error(payload.detail || `导出失败（${response.status}）`);
        }
        if (isPreview) {
          const payload = await response.json();
          if (!payload || typeof payload.markdown !== 'string') throw new Error('预览内容无效');
          if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
          markdownPreviewText.textContent = payload.markdown;
          markdownPreview.hidden = false;
          citationsFeedback.textContent = '引用清单预览已生成。';
        } else {
          const blob = await response.blob();
          if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
          const downloadUrl = URL.createObjectURL(blob);
          const link = document.createElement('a');
          const disposition = response.headers.get('Content-Disposition') || '';
          link.href = downloadUrl;
          link.download = disposition.match(/filename="?([^";]+)"?/i)?.[1] || 'citation-list.md';
          document.body.append(link);
          link.click();
          link.remove();
          window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
          citationsFeedback.textContent = '已下载 Markdown 引用清单。';
        }
      } catch (error) {
        if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
        citationsFeedback.textContent = error.message || '引用清单操作失败，请稍后重试。';
        citationsFeedback.dataset.kind = 'error';
      } finally {
        if (currentAnswerForExport === answerForExport && currentCollection === collection && revision === collectionRevision) {
          button.disabled = !sources.length;
          button.textContent = idleLabel;
        }
      }
    }
    async function downloadAnswer(format, button, feedback) {
      if (currentAnswerForExport !== answerForExport || currentCollection !== collection || button.disabled) return;
      const isDocx = format === 'docx';
      const idleLabel = isDocx ? '下载 Word 文档' : '下载 Markdown 答案卡';
      button.disabled = true;
      button.textContent = isDocx ? '正在生成 Word 文档…' : '正在准备答案卡…';
      feedback.textContent = '';
      delete feedback.dataset.kind;
      try {
        const response = await fetch(isDocx ? '/api/answer-export.docx' : '/api/answer-export', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(answerForExport),
        });
        if (!response.ok) {
          const payload = await response.json();
          throw new Error(payload.detail || `导出失败（${response.status}）`);
        }
        const blob = await response.blob();
        if (currentAnswerForExport !== answerForExport || currentCollection !== collection || revision !== collectionRevision) return;
        const downloadUrl = URL.createObjectURL(blob);
        const link = document.createElement('a');
        const disposition = response.headers.get('Content-Disposition') || '';
        const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || (isDocx ? 'answer.docx' : 'answer.md');
        link.href = downloadUrl;
        link.download = filename;
        document.body.append(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
        feedback.textContent = isDocx ? '已下载 Word 文档。' : '已下载 Markdown 答案卡。';
      } catch (error) {
        feedback.textContent = error.message;
        feedback.dataset.kind = 'error';
      } finally {
        button.disabled = false;
        button.textContent = idleLabel;
      }
    }

    exportRow.append(previewButton, previewFeedback, citationsPreviewButton, citationsDownloadButton, citationsFeedback);
    citationsPreviewButton.addEventListener('click', () => runCitationAction('preview'));
    citationsDownloadButton.addEventListener('click', () => runCitationAction('download'));
    markdownButton.addEventListener('click', () => downloadAnswer('markdown', markdownButton, markdownFeedback));
    docxButton.addEventListener('click', () => downloadAnswer('docx', docxButton, docxFeedback));
    addToFaqBookButton.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('faqbookadd', {
        detail: {
          question, answer: answer.answer || '', sources, collection,
          button: addToFaqBookButton, feedback: addToFaqBookFeedback,
        },
      }));
    });
    exportRow.append(markdownButton, docxButton, chatPinButton, bookmarkButton, noteSaveButton, addToFaqBookButton, chatPinFeedback, bookmarkFeedback, addToFaqBookFeedback, markdownFeedback, docxFeedback);
    content.append(exportRow);
    content.append(markdownPreview);
    content.append(noteForm, noteFeedback);
    if (answer.answer?.trim()) content.append(createAnswerShareControls(answerForExport));
    const followUp = node('button', 'button button-outline answer-follow-up', '继续追问');
    if (selection) followUp.classList.add('answer-selection-follow-up');
    followUp.type = 'button';
    followUp.addEventListener('click', () => {
      if (elements.question.value.trim() === question) elements.question.value = '';
      elements.question.focus({ preventScroll: true });
      elements.question.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    content.append(followUp);
    conversationTurns = [...conversationTurns, { question, answer: answer.answer || '', sources, collection }];
    elements.answerArea.replaceChildren(content);
    window.dispatchEvent(new CustomEvent('answerready', {
      detail: {
        question,
        answer: answer.answer || '',
        sources,
        collection,
        mode,
        answerArea: elements.answerArea,
      },
    }));
  } catch (error) {
    if (collection === currentCollection && revision === collectionRevision && requestVersion === askRequestVersion) {
      conversationNotice = conversationTurns.length ? '本轮提问失败；已完成的问答仍可用于继续追问。' : '本轮提问失败，请重试。';
      const message = node('p', 'answer-error', error.message);
      elements.answerArea.replaceChildren(message);
    }
  } finally {
    if (requestVersion === askRequestVersion) {
      pendingAnswerSnapshot = null;
      conversationBusy = false;
      renderConversation();
      setButtonBusy(elements.askButton, false, askButtonLabel());
    }
  }
});

elements.openSourceCompareButton.addEventListener('click', () => {
  elements.compareForm.scrollIntoView({ behavior: 'smooth', block: 'center' });
  elements.compareQuestion.focus({ preventScroll: true });
});

elements.openVersionCompareButton.addEventListener('click', () => {
  versionCompareMode = !versionCompareMode;
  if (!versionCompareMode) {
    versionOldDocumentId = null;
    versionNewDocumentId = null;
  }
  elements.versionComparePicker.hidden = !versionCompareMode;
  document.querySelector('.documents-panel').classList.toggle('is-version-compare-mode', versionCompareMode);
  renderDocumentList(loadedDocuments);
  if (versionCompareMode) {
    elements.versionComparePicker.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    elements.documentList.querySelector('[data-version-role="old"]')?.focus({ preventScroll: true });
  }
});

elements.versionCompareClear.addEventListener('click', () => {
  versionOldDocumentId = null;
  versionNewDocumentId = null;
  updateVersionCompareSelectionUI();
});

elements.versionCompareCancel.addEventListener('click', () => {
  versionCompareMode = false;
  versionOldDocumentId = null;
  versionNewDocumentId = null;
  elements.versionComparePicker.hidden = true;
  document.querySelector('.documents-panel').classList.remove('is-version-compare-mode');
  renderDocumentList(loadedDocuments);
});

elements.versionCompareSubmit.addEventListener('click', async () => {
  if (versionComparisonBusy || versionOldDocumentId === null || versionNewDocumentId === null) return;
  versionComparisonBusy = true;
  const comparisonCollection = currentCollection;
  const documentAId = Number(versionOldDocumentId);
  const documentBId = Number(versionNewDocumentId);
  updateVersionCompareSelectionUI();
  elements.versionComparisonPanel.hidden = false;
  elements.versionComparisonSummary.textContent = '正在按章节比较两版文档…';
  elements.versionSectionToc.replaceChildren();
  elements.versionSectionList.replaceChildren(node('p', 'loading-state', '正在读取已有提取文本并匹配章节…'));
  elements.versionComparisonPanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
  try {
    const comparison = await request('/api/document-compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        collection: comparisonCollection,
        document_a_id: documentAId,
        document_b_id: documentBId,
      }),
    });
    if (comparisonCollection !== currentCollection) return;
    renderVersionComparison(comparison);
  } catch (error) {
    if (comparisonCollection !== currentCollection) return;
    elements.versionComparisonSummary.textContent = error.message;
    elements.versionComparisonSummary.dataset.kind = 'error';
    elements.versionSectionList.replaceChildren();
  } finally {
    versionComparisonBusy = false;
    updateVersionCompareSelectionUI();
  }
});

elements.versionOnlyChanges.addEventListener('change', () => {
  if (currentVersionComparison) renderVersionComparison(currentVersionComparison);
});

elements.versionDownloadMarkdown.addEventListener('click', () => {
  if (!currentVersionComparisonMarkdown) return;
  const file = new Blob([currentVersionComparisonMarkdown], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(file);
  const link = node('a');
  link.href = url;
  link.download = '文档改动清单.md';
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
});

elements.versionComparisonBack.addEventListener('click', () => {
  elements.versionComparisonPanel.hidden = true;
  document.querySelector('.documents-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
});

elements.compareQuestion.addEventListener('input', updateCompareAvailability);
elements.addCompareDimension.addEventListener('click', () => addComparisonDimension());
elements.refreshComparisonMatrices.addEventListener('click', () => {
  refreshComparisonMatrices().catch((error) => showComparisonFeedback(error.message, 'error'));
});
elements.downloadComparisonMarkdown.addEventListener('click', () => downloadComparison('markdown'));
elements.downloadComparisonCsv.addEventListener('click', () => downloadComparison('csv'));

elements.compareForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const question = elements.compareQuestion.value.trim();
  const documentIds = [...elements.compareSourcePicker.querySelectorAll('input[type="checkbox"]:checked')]
    .map((input) => Number(input.value));
  const comparisonCollection = currentCollection;
  const dimensions = comparisonDimensions();
  if (comparisonBusy || !question || documentIds.length < 2 || documentIds.length > 4) return;
  comparisonBusy = true;
  setButtonBusy(elements.compareButton, true, '正在比较…');
  currentComparisonMatrix = null;
  elements.downloadComparisonMarkdown.disabled = true;
  elements.downloadComparisonCsv.disabled = true;
  showComparisonFeedback('');
  elements.comparisonResult.hidden = false;
  elements.sourceComparisonTable.replaceChildren(node('div', 'loading-state', '正在按资料检索原文并生成对照表…'));
  try {
    const comparison = await request(comparisonMatrixPath(), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        collection: comparisonCollection,
        document_ids: documentIds,
        question,
        dimensions,
        limit: 5,
        synthesize: elements.compareSynthesize.checked,
      }),
    });
    if (comparisonCollection !== currentCollection) return;
    currentComparisonMatrix = comparison;
    elements.downloadComparisonMarkdown.disabled = false;
    elements.downloadComparisonCsv.disabled = false;
    elements.compareMode.textContent = comparison.mode === 'llm' ? '已配置模型生成' : '检索证据';
    elements.compareMode.dataset.mode = comparison.mode === 'llm' ? 'llm' : 'extractive';
    elements.compareNotice.hidden = !comparison.notice;
    elements.compareNotice.textContent = comparison.notice || '';
    renderComparisonMatrix(comparison);
    await refreshComparisonMatrices(comparison.id);
    showComparisonFeedback('比较表已生成并自动保存，可编辑任意单元格。');
  } catch (error) {
    elements.comparisonResult.hidden = true;
    showComparisonFeedback(error.message, 'error');
  } finally {
    comparisonBusy = false;
    setButtonBusy(elements.compareButton, false, '开始比较');
    updateCompareAvailability();
  }
});

elements.showWorkspaceView.addEventListener('click', () => setWorkspaceView('workspace'));
elements.showKnowledgeBaseCompareView.addEventListener('click', () => {
  setWorkspaceView('knowledge-base-compare');
  document.querySelector('.ask-panel').scrollIntoView({ behavior: 'smooth', block: 'start' });
  elements.question.focus({ preventScroll: true });
});
elements.knowledgeBaseCompareEnabled.addEventListener('change', () => {
  setWorkspaceView(elements.knowledgeBaseCompareEnabled.checked ? 'knowledge-base-compare' : 'workspace');
});
elements.showFaqView.addEventListener('click', () => setWorkspaceView('faq'));
elements.showFaqBooksView.addEventListener('click', () => setWorkspaceView('faq-books'));
elements.showGlossariesView.addEventListener('click', () => setWorkspaceView('glossaries'));
elements.showAnnotationsView.addEventListener('click', () => setWorkspaceView('annotations'));
elements.showAnswerBookmarksView.addEventListener('click', () => setWorkspaceView('answer-bookmarks'));
elements.showAnswerNotesView.addEventListener('click', () => setWorkspaceView('answer-notes'));
window.addEventListener('answerbookmarkview', (event) => {
  const { collection, bookmarkId } = event.detail;
  if (collection !== currentCollection) {
    elements.collectionSelect.value = collection;
    elements.collectionSelect.dispatchEvent(new Event('change'));
  }
  setWorkspaceView('answer-bookmarks', { bookmarkId });
});
window.addEventListener('answernoteopen', (event) => {
  const { collection, noteId } = event.detail;
  if (collection !== currentCollection) {
    elements.collectionSelect.value = collection;
    elements.collectionSelect.dispatchEvent(new Event('change'));
  }
  setWorkspaceView('answer-notes', { noteId });
});
elements.showTablesView.addEventListener('click', () => setWorkspaceView('tables'));
elements.showStudyCardsView.addEventListener('click', () => setWorkspaceView('study-cards'));
elements.showBatchAnswersView.addEventListener('click', () => {
  setWorkspaceView('batch');
});

window.addEventListener('collectionchange', () => {
  renderChatPinDetail(null);
  chatPins = [];
  chatPinsCollection = null;
  chatPinsLoaded = false;
  renderChatPinsHomeList();
  setChatPinFeedback('');
  void refreshChatPins();
  currentBatchRun = null;
  batchRuns = [];
  currentTable = null;
  currentTableId = null;
  currentTables = [];
  updateKnowledgeArchiveAvailability();
  currentTableSheet = null;
  currentTableOffset = 0;
  elements.tableControls.hidden = true;
  elements.tableAnswer.replaceChildren();
  refreshTableList(null).catch((error) => showTableFeedback(error.message, 'error'));
  if (!elements.batchPanel.hidden) {
    refreshBatchRuns().catch((error) => showBatchFeedback(error.message, 'error'));
  }
});

elements.chatPinsRefreshButton.addEventListener('click', () => {
  void refreshChatPins();
});

elements.batchAnswerForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = elements.batchQuestionSet.files[0];
  if (!file) return;
  setButtonBusy(elements.batchRunButton, true, '正在运行…');
  showBatchFeedback('正在读取问题集并检索依据…');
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
    showBatchFeedback(`已在“${run.name}”中保存 ${run.items.length} 个答案。`);
    await refreshBatchRuns();
  } catch (error) {
    showBatchFeedback(error.message, 'error');
  } finally {
    setButtonBusy(elements.batchRunButton, false, '运行问题集');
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
  window.questionSourceFilters.mount(elements.questionSourceFilters);
  renderInlineSelection();
  ['价格', '部署方式', '服务期限'].forEach((dimension) => addComparisonDimension(dimension));
  await refreshCollections();
  collectionChanged({ restore: true });
  await Promise.all([refreshStatus(), refreshDocuments()]);
  await restoreWorkspaceFromUrl();
}

initializeWorkspace().catch((error) => {
  elements.connection.textContent = '服务器不可用';
  elements.connection.dataset.state = 'error';
  elements.collectionSelect.replaceChildren(new Option('未连接', ''));
  elements.collectionSelect.disabled = true;
  updateSearchCollectionScope();
  elements.collectionCount.textContent = error.message;
});
